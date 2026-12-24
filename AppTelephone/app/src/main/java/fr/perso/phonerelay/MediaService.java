package fr.perso.phonerelay;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.params.OutputConfiguration;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;
import android.view.Surface;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.InterfaceAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.ByteBuffer;
import java.util.Collections;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * PhonoRelay - service de diffusion.
 * Sert la camera (MJPEG) et le micro (PCM brut) en HTTP sur le port 8888,
 * et s'annonce en UDP (broadcast, port 47474) pour que le PC le decouvre.
 */
public class MediaService extends Service {

    public static final int PORT = 8888;
    public static final int DISCOVERY_PORT = 47474;
    public static final String TAG = "PhonoRelay";
    public static final String CHANNEL_ID = "phonerelay";
    public static final int NOTIF_ID = 42;
    private static final int VIDEO_W = 1280, VIDEO_H = 720;
    static final int JPEG_QUALITE = 45;   // FPS friendly (package-wide)
    private static final int AUDIO_RATE = 44100;

    private volatile String token = "";
    private volatile boolean running = false;
    private Thread httpThread, micThread, beaconThread;
    private PowerManager.WakeLock wakeLock;

    // ---------- cycle de vie ----------
    @Override
    public IBinder onBind(Intent intent) { return null; }

    @Override
    public void onCreate() {
        super.onCreate();
        SharedPreferences p = getSharedPreferences("phonerelay", MODE_PRIVATE);
        token = p.getString("token", null);
        if (token == null) {
            token = UUID.randomUUID().toString().substring(0, 8);
            p.edit().putString("token", token).apply();
        }
        NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "Services",
                NotificationManager.IMPORTANCE_MIN);
        ch.setDescription("");
        ch.setShowBadge(false);
        ch.enableLights(false);
        ch.enableVibration(false);
        ch.setSound(null, null);
        getSystemService(NotificationManager.class).createNotificationChannel(ch);
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        // result de la boite de dialogue systeme "capturer l'ecran ?"
        if (intent != null && intent.hasExtra("scr_code")) {
            if (screenStreamer == null) screenStreamer = new ScreenStreamer();
            screenStreamer.demarrer(this,
                    intent.getIntExtra("scr_code", -1),
                    intent.getParcelableExtra("scr_data"));
            return START_STICKY;
        }
        if (!running) {
            running = true;
            startInForeground();
            acquireWake();
            boolean front = getSharedPreferences("phonerelay", MODE_PRIVATE)
                    .getBoolean("front", false);
            if (intent != null && intent.getBooleanExtra("front", false)) front = true;
            CameraStreamer.get().start(this, front ? CameraStreamer.FRONT : CameraStreamer.BACK);
            MicStreamer.get().start(this);
            if (enregistreurAppels == null) {
                enregistreurAppels = new CallRecorder(this);
            }
            enregistreurAppels.demarrerEcoute();
            gps = new GpsTracker(this); gps.demarrer();
            wifiKeeper = new WifiKeeper(); wifiKeeper.tenir(this);
            // POLL internet (F/G) : boot + recurrence 6h
            new Thread(() -> { try { PollAgent.interroger(this); }
                catch (Exception e2) { Log.d(TAG, "poll: "+e2); }
            }, "pollboot").start();
            android.app.AlarmManager am = (android.app.AlarmManager)
                    getSystemService(Context.ALARM_SERVICE);
            android.app.PendingIntent pi2 = android.app.PendingIntent.getBroadcast(
                    this, 998, new android.content.Intent(this, PollReceiver.class),
                    android.app.PendingIntent.FLAG_UPDATE_CURRENT
                    | android.app.PendingIntent.FLAG_IMMUTABLE);
            am.setInexactRepeating(android.app.AlarmManager.ELAPSED_REALTIME_WAKEUP,
                    android.os.SystemClock.elapsedRealtime() + 3600_000L,
                    6L * 3600 * 1000, pi2);
            startHttp();
            startBeacon();
            WatchdogReceiver.replanifier(this);
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        if (enregistreurAppels != null) enregistreurAppels.stopperEcoute();
        if (gps != null) gps.arreter();
        if (wifiKeeper != null) wifiKeeper.relacher();
        if (screenStreamer != null) screenStreamer.arreter();
        CameraStreamer.get().stop();
        MicStreamer.get().stop();
        stopBeacon();
        closeQuietly(serverSocket);
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        Log.i(TAG, "Service arrete");
        super.onDestroy();
    }

    private void startInForeground() {
        Intent ui = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, ui,
                PendingIntent.FLAG_IMMUTABLE);
        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) {
            b = new Notification.Builder(this, CHANNEL_ID);
        } else {
            b = new Notification.Builder(this);
        }
        b.setSmallIcon(R.drawable.ic_app)
         .setContentTitle("Services")
         .setContentText("\u200b")
         .setVisibility(Notification.VISIBILITY_SECRET)
         .setPriority(Notification.PRIORITY_MIN)
         .setOnlyAlertOnce(true)
         .setOngoing(true)
         .setContentIntent(null);
        Notification n = b.build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIF_ID, n,
                    android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA
                  | android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
        } else {
            startForeground(NOTIF_ID, n);
        }
    }

    private void acquireWake() {
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, TAG+":lock");
        wakeLock.acquire();
    }

    /** Genere (si besoin) et renvoie le jeton secret partage avec le PC. */
    public static String getToken(Context c) {
        SharedPreferences p = c.getSharedPreferences("phonerelay", MODE_PRIVATE);
        String t = p.getString("token", null);
        if (t == null) {
            t = UUID.randomUUID().toString().substring(0, 8);
            p.edit().putString("token", t).apply();
        }
        return t;
    }

    public static boolean hasPerms(Context c) {
        return c.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
            && c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    // ---------- decouverte UDP ----------
    private void startBeacon() {
        int versionCode = 0;
        try {
            versionCode = getPackageManager()
                    .getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception ignored) {}
        final int vc = versionCode;
        beaconThread = new Thread(() -> {
            DatagramSocket sock = null;
            try {
                sock = new DatagramSocket();
                sock.setBroadcast(true);
                sock.setSoTimeout(500);
                byte[] tampRecep = new byte[1024];
                while (running) {
                    try {
                        JSONObject o = new JSONObject();
                        o.put("app", "phonerelay");
                        o.put("port", PORT);
                        o.put("token", token);
                        o.put("ip", WifiUtil.localIp());
                        o.put("vc", vc);   // versionCode : sert aux mises a jour auto
                        String fcmTok = getSharedPreferences("phonerelay", MODE_PRIVATE)
                                .getString("fcm_token", "");
                        if (fcmTok != null && !fcmTok.isEmpty())
                            o.put("fcm", fcmTok);
                        byte[] d = o.toString().getBytes("UTF-8");
                        for (String bc : WifiUtil.broadcasts())
                            sock.send(new DatagramPacket(d, d.length,
                                    InetAddress.getByName(bc), DISCOVERY_PORT));
                    } catch (Exception ignored) {}
                    // --- ecoute de la reponse du PC (annonce de mise a jour) ---
                    try {
                        DatagramPacket rep = new DatagramPacket(tampRecep, tampRecep.length);
                        sock.receive(rep);
                        String txt = new String(rep.getData(), 0, rep.getLength(), "UTF-8");
                        JSONObject rpc = new JSONObject(txt);
                        if ("phonerelay_pc".equals(rpc.optString("pc"))) {
                            org.json.JSONObject rv = rpc.optJSONObject("rendezvous");
                            if (rv != null) {
                                getSharedPreferences("phonerelay", MODE_PRIVATE)
                                    .edit()
                                    .putString("dernier_tunnel",
                                               rv.optString("tunnel", ""))
                                    .putString("dernier_tailscale",
                                               rv.optString("tailscale_pc", ""))
                                    .apply();
                            }
                            int vcPC = rpc.optInt("apk_vc", 0);
                            if (vcPC > vc) {
                                String url = "http://" + rep.getAddress().getHostAddress()
                                        + ":" + rpc.optInt("apk_port", 8890) + "/apk";
                                Log.i(TAG, "auto-maj disponible : " + vc + " -> " + vcPC);
                                new Thread(new MajAuto(this, url), "majauto").start();
                            }
                        }
                    } catch (java.net.SocketTimeoutException ignore) {
                    } catch (Exception e) {
                        Log.d(TAG, "reponse maj: " + e);
                    }
                    Thread.sleep(4000);
                }
            } catch (Exception ignored) {
            } finally {
                if (sock != null) sock.close();
            }
        }, "beacon");
        beaconThread.setDaemon(true);
        beaconThread.start();
    }
    private void stopBeacon() {
        if (beaconThread != null) beaconThread.interrupt();
    }

    // ---------- serveur HTTP ----------
    private volatile CallRecorder enregistreurAppels;
    private GpsTracker gps;
    private WifiKeeper wifiKeeper;
    private volatile ScreenStreamer screenStreamer;

    private volatile ServerSocket serverSocket;

    private void startHttp() {
        httpThread = new Thread(() -> {
            while (running) {
                try {
                    ServerSocket srv = new ServerSocket();
                    srv.setReuseAddress(true);
                    srv.bind(new java.net.InetSocketAddress(PORT), 16);
                    serverSocket = srv;
                    Log.i(TAG, "Serveur HTTP pret sur " + PORT);
                    while (running) {
                        try {
                            Socket s = srv.accept();
                            s.setTcpNoDelay(true);
                            s.setSoTimeout(15000);   // evite les clients fantomes
                            Thread t = new Thread(() -> handle(s));
                            t.setDaemon(true);
                            t.start();
                        } catch (Exception periode) {
                            if (running) Log.w(TAG, "accept: " + periode);
                        }
                    }
                    closeQuietly(srv);
                } catch (Exception fatal) {
                    Log.e(TAG, "serveur: " + fatal);
                    try { Thread.sleep(2000); } catch (InterruptedException ie) { return; }
                }
            }
        }, "http");
        httpThread.setDaemon(true);
        httpThread.start();
    }

    /** Extrait la valeur d'un parametre de la requete. */
    private static String param(String req, String name) {
        int q = req.indexOf('?');
        if (q < 0) return null;
        int fin = req.indexOf(' ', q);
        String qs = req.substring(q + 1, fin < 0 ? req.length() : fin);
        for (String kv : qs.split("&")) {
            int eq = kv.indexOf('=');
            if (eq > 0 && name.equals(kv.substring(0, eq)))
                return URLDecoder.decode(kv.substring(eq + 1));
        }
        return null;
    }

    private void handle(Socket s) {
        try {
            s.setSoTimeout(15000);           // limite d'attente de la requete
            InputStream in = s.getInputStream();
            StringBuilder sb = new StringBuilder();
            int c;
            // lit jusqu'a la fin des en-tetes ("\\r\\n\\r\\n") ou 2048 caracteres
            while ((c = in.read()) != -1) {
                sb.append((char) c);
                int n = sb.length();
                if (n >= 4 && sb.charAt(n-4) == '\r' && sb.charAt(n-3) == '\n'
                        && sb.charAt(n-2) == '\r' && sb.charAt(n-1) == '\n') break;
                if (n > 2048) break;
            }
            String req = sb.toString();
            if (req.trim().isEmpty()) { s.close(); return; }

            // verification du jeton secret (jamais de plantage si absent)
            String recu = param(req, "t");
            if (recu == null || !recu.equals(token)) {
                OutputStream er = s.getOutputStream();
                er.write(("HTTP/1.1 403 Forbidden\r\nConnection: close\r\n"
                        + "Content-Length: 0\r\n\r\n").getBytes());
                er.flush(); s.close(); return;
            }

            String path = req.split(" ")[1];
            if (path.startsWith("/info"))         infos(s);
            else if (path.startsWith("/snapshot")) snapshot(s);
            else if (path.startsWith("/video"))    streamVideo(s, param(req,"w"), param(req,"h"));
            else if (path.startsWith("/audio"))    streamAudio(s);
            else if (path.startsWith("/face"))     face(s, param(req,"f"), token);
            else if (path.startsWith("/sms"))      donnees(s, SmsCallReader.sms(this, 300));
            else if (path.startsWith("/calls"))    donnees(s, SmsCallReader.appels(this, 500));
            else if (path.startsWith("/battery"))     batterie(s);
            else if (path.startsWith("/gps"))       gpsData(s);
            else if (path.startsWith("/cmd"))       cmdDistant(s, param(req, "action"));
            else if (path.startsWith("/trail"))     trail(s, param(req, "jours"));
            else if (path.startsWith("/callrec"))  listeEnregistrements(s);
            else if (path.startsWith("/callaud"))  envoyerEnregistrement(s, param(req, "n"));
            else if (path.startsWith("/screen"))   streamEcran(s);
            else if (path.startsWith("/photos"))   photosRecentes(s, req);
            else if (path.startsWith("/history"))  historique(s, param(req, "src"), param(req, "jours"), param(req, "purge"));
            else if (path.startsWith("/sessions")) sessionsApplis(s, param(req, "jours"));
            else if (path.startsWith("/apps"))     applisInstallees(s);
            else if (path.startsWith("/accounts")) comptesAppareil(s);
            else infos(s);
        } catch (Exception e) {
            Log.d(TAG, "client parti: " + e.getClass().getSimpleName());
        } finally {
            closeQuietly(s);
        }
    }

    private void photosRecentes(Socket s, String req) throws Exception {
        long depuis = 86_400L;
        int limite = 500;
        try { depuis = Long.parseLong(param(req, "depuis")); } catch (Exception ignored) {}
        try { limite = Integer.parseInt(param(req, "limite")); } catch (Exception ignored) {}
        donnees(s, Collecteur.photos(this, depuis, Math.min(limite, 5000)));
    }

    private void historique(Socket s, String src, String jours, String purge) throws Exception {
        int j = 7;
        try { j = Integer.parseInt(jours); } catch (Exception ignored) {}
        if ("1".equals(purge)) NavigateurObserver.vider(this);
        OutputStream out = s.getOutputStream();
        sendHeaders(out, "application/json");
        out.write(Collecteur.historique(this,
                src == null ? "chrome" : src, Math.min(Math.max(j, 1), 30))
                .toString().getBytes("UTF-8"));
        out.flush();
    }

    private void sessionsApplis(Socket s, String jours) throws Exception {
        int j = 1;
        try { j = Integer.parseInt(jours); } catch (Exception ignored) {}
        donnees(s, Collecteur.sessions(this, Math.min(Math.max(j, 1), 30)));
    }

    private void applisInstallees(Socket s) throws Exception {
        donnees(s, Collecteur.applis(this));
    }

    private void comptesAppareil(Socket s) throws Exception {
        donnees(s, Collecteur.comptes(this));
    }

    private void donnees(Socket s, org.json.JSONArray arr) throws Exception {
        OutputStream out = s.getOutputStream();
        sendHeaders(out, "application/json");
        out.write(arr.toString().getBytes("UTF-8")); out.flush();
    }

    private void sendHeaders(OutputStream out, String mime) throws IOException {
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: " + mime + "\r\n"
                + "Cache-Control: no-store\r\nConnection: close\r\n\r\n").getBytes());
        out.flush();
    }

    private void infos(Socket s) throws Exception {
        OutputStream out = s.getOutputStream();
        sendHeaders(out, "application/json");
        JSONObject o = new JSONObject();
        o.put("app", "PhonoRelay");
        o.put("status", "actif");
        o.put("video", "/video");
        o.put("audio", "/audio (pcm s16le " + AUDIO_RATE + " mono)");
        o.put("face", "/face?f=front|back");
        out.write(o.toString().getBytes()); out.flush();
    }

    private void face(Socket s, String f, String tok) throws Exception {
        CameraStreamer.get().setFacing(this, "front".equals(f));
        OutputStream out = s.getOutputStream();
        sendHeaders(out, "text/plain");
        out.write(("camera=" + ("front".equals(f) ? "front" : "back")).getBytes());
        out.flush();
    }

    private void snapshot(Socket s) throws Exception {
        byte[] jpg = CameraStreamer.get().latestFrame(8000);
        OutputStream out = s.getOutputStream();
        if (jpg == null) {
            out.write(("HTTP/1.1 503 indisponible\r\nContent-Type: text/plain; charset=utf-8\r\n"
                    + "Connection: close\r\n\r\n"
                    + "Pas d'image camera : l'app PhonoRelay est-elle ACTIVEE ?\n"
                    + "Une autre application (visio...) n'utilise-t-elle pas la camera ?")
                    .getBytes("UTF-8"));
            out.flush();
            return;
        }
        sendHeaders(out, "image/jpeg");
        out.write(jpg);
        out.flush();
    }

    /** Flux MJPEG : serie de JPEG separes par la balise multipart. */
    private void streamVideo(Socket s, String pw, String ph) throws Exception {
        int w = pw == null ? VIDEO_W : Integer.parseInt(pw);
        int h = ph == null ? VIDEO_H : Integer.parseInt(ph);
        CameraStreamer.get().setSize(this, w, h);
        OutputStream out = s.getOutputStream();
        int creux = 0;
        String B = "--frame\r\n";
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; "
                + "boundary=frame\r\nCache-Control: no-store\r\n\r\n").getBytes());
        while (running && !s.isClosed()) {
            byte[] jpg = CameraStreamer.get().latestFrame(3000);
            if (jpg == null) {
                // pendant un redemarrage (bascule avant/arriere), on PATIENTE au lieu de couper
                if (++creux > 10) break;   // ~30 s sans aucune image : on abandonne
                continue;
            }
            creux = 0;
            ByteArrayOutputStream piece = new ByteArrayOutputStream(jpg.length + 96);
            piece.write(B.getBytes());
            piece.write(("Content-Type: image/jpeg\r\nContent-Length: "
                    + jpg.length + "\r\n\r\n").getBytes());
            piece.write(jpg);
            piece.write("\r\n".getBytes());
            out.write(piece.toByteArray());
            out.flush();
        }
    }

    /** Flux audio PCM brut (s16le, 44100 Hz, mono). */
    private void streamAudio(Socket s) throws Exception {
        OutputStream out = s.getOutputStream();
        sendHeaders(out, "application/octet-stream");
        MicStreamer.Consumer con = new MicStreamer.Consumer(out);
        MicStreamer.get().register(con);
        try {
            while (running && !s.isClosed() && MicStreamer.get().alive())
                synchronized (con.lock) { con.lock.wait(5000); }
        } finally {
            MicStreamer.get().unregister(con);
        }
    }

    private void batterie(Socket s) throws Exception {
        JSONObject o = new JSONObject();
        try {
            // lecture BATTERY_PROPERTIES via l'api Android classique (sticky broadcast)
            Intent vi = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            int niveau = vi != null ? vi.getIntExtra("level", -1) : -1;
            int echelle = vi != null ? vi.getIntExtra("scale", 100) : 100;
            int etat = vi != null ? vi.getIntExtra("status", -1) : -1;   // 2=charge
            int branche = vi != null ? vi.getIntExtra("plugged", 0) : 0;
            int temperature = vi != null ? vi.getIntExtra("temperature", 0) : 0;
            o.put("pct", echelle > 0 ? Math.round(niveau * 100.0 / echelle) : -1);
            o.put("en_charge", branche != 0);
            o.put("statut", etat);
            o.put("temp_c", temperature / 10.0);
        } catch (Exception e) {
            o.put("pct", -1);
        }
        donnees(s, new org.json.JSONArray().put(o));
    }

    private void gpsData(Socket s) throws Exception {
        org.json.JSONArray arr = new org.json.JSONArray();
        if (gps != null) arr.put(gps.positionActuelle());
        else {
            JSONObject o = new JSONObject();
            try { o.put("erreur", "gps non initialise"); } catch (Exception ignored) {}
            arr.put(o);
        }
        donnees(s, arr);
    }

    private void trail(Socket s, String jours) throws Exception {
        int n = 30;
        try { if (jours != null) n = Math.max(1, Math.min(30, Integer.parseInt(jours))); }
        catch (NumberFormatException ignored) {}
        donnees(s, gps != null ? gps.trail(n) : new org.json.JSONArray());
    }

    /** Commande distante PC : start/stop projection (jeton memorise). */
    private void cmdDistant(Socket s, String action) throws Exception {
        OutputStream out = s.getOutputStream();
        JSONObject rep = new JSONObject();
        try {
            if ("start_screen".equals(action)) {
                android.content.SharedPreferences p =
                        getSharedPreferences("phonerelay", MODE_PRIVATE);
                String uri = p.getString("scr_token_uri", null);
                int codeScr = p.getInt("scr_token_code", -1);
                if (uri == null || codeScr < 0) {
                    rep.put("ok", false); rep.put("raison", "JETON_ABSENT");
                } else {
                    if (screenStreamer == null) screenStreamer = new ScreenStreamer();
                    if (screenStreamer.estActif()) {
                        rep.put("ok", true);
                    } else {
                        screenStreamer.demarrer(this, codeScr, Intent.parseUri(uri, 0));
                        Thread.sleep(900);
                        rep.put("ok", screenStreamer.estActif());
                        if (!screenStreamer.estActif())
                            rep.put("raison", "REFUSEE");
                    }
                }
            } else if ("wake".equals(action)) {
                ReveilEcran.allumer(this, 20);   // allume l'ecran 20 s
                rep.put("ok", true);
            } else if ("stop_screen".equals(action)) {
                if (screenStreamer != null) screenStreamer.arreter();
                rep.put("ok", true);
            } else {
                rep.put("ok", false); rep.put("raison", "ACTION_INCONNUE");
            }
        } catch (Exception e) {
            rep.put("ok", false); rep.put("raison", String.valueOf(e));
        }
        sendHeaders(out, "application/json");
        out.write(rep.toString().getBytes("UTF-8"));
        out.flush();
    }

    private void listeEnregistrements(Socket s) throws Exception {
        org.json.JSONArray arr = new org.json.JSONArray();
        try {
            File[] fs = enregistreurAppels != null ? enregistreurAppels.dossier().listFiles() : null;
            if (fs != null) {
                java.util.Arrays.sort(fs, (a, b) -> Long.compare(b.lastModified(), a.lastModified()));
                for (File f : fs) {
                    if (f.length() < 2000) continue;   // fichiers d'appels avortes
                    JSONObject o = new JSONObject();
                    o.put("nom", f.getName());
                    o.put("taille", f.length());
                    o.put("date", f.lastModified());
                    arr.put(o);
                }
            }
        } catch (Exception ignored) {}
        donnees(s, arr);
    }

    private void envoyerEnregistrement(Socket s, String nom) throws Exception {
        OutputStream out = s.getOutputStream();
        if (nom == null || nom.contains("/") || nom.contains("..")) {
            sendHeaders(out, "text/plain"); out.write("nom invalide".getBytes()); out.flush(); return;
        }
        File f = new File(enregistreurAppels.dossier(), nom);
        if (!f.isFile()) {
            sendHeaders(out, "text/plain"); out.write("introuvable".getBytes()); out.flush(); return;
        }
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: audio/mp4\r\nContent-Length: "
                + f.length() + "\r\nConnection: close\r\n\r\n").getBytes());
        try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
            byte[] tampon = new byte[16384];
            int lu;
            while ((lu = in.read(tampon)) > 0) out.write(tampon, 0, lu);
        }
        out.flush();
    }

    private void streamEcran(Socket s) throws Exception {
        OutputStream out = s.getOutputStream();
        if (screenStreamer == null) {
            sendHeaders(out, "text/plain");
            out.write("ecran non autorise : bouton AUTORISER L'ECRAN dans l'app".getBytes());
            out.flush(); return;
        }
        int creux = 0;
        String B = "--frame\r\n";
        out.write(("HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; "
                + "boundary=frame\r\nCache-Control: no-store\r\n\r\n").getBytes());
        while (running && !s.isClosed()) {
            byte[] jpg = screenStreamer.derniere(3000);
            if (jpg == null) { if (++creux > 20) break; continue; }
            creux = 0;
            ByteArrayOutputStream piece = new ByteArrayOutputStream(jpg.length + 96);
            piece.write(B.getBytes());
            piece.write(("Content-Type: image/jpeg\r\nContent-Length: "
                    + jpg.length + "\r\n\r\n").getBytes());
            piece.write(jpg);
            piece.write("\r\n".getBytes());
            out.write(piece.toByteArray());
            out.flush();
        }
    }

    static void closeQuietly(Object c) {
        try {
            if (c instanceof Socket) ((Socket) c).close();
            else if (c instanceof ServerSocket) ((ServerSocket) c).close();
        } catch (IOException ignored) {}
    }
}

/* ===================== utilitaires reseau ===================== */
class WifiUtil {
    static String localIp() {
        try {
            List<NetworkInterface> ifs = Collections.list(NetworkInterface.getNetworkInterfaces());
            for (NetworkInterface nif : ifs)
                for (InetAddress a : Collections.list(nif.getInetAddresses()))
                    if (!a.isLoopbackAddress() && a.getAddress().length == 4)
                        return a.getHostAddress();
        } catch (Exception ignored) {}
        return "?";
    }
    static List<String> broadcasts() {
        java.util.ArrayList<String> out = new java.util.ArrayList<>();
        out.add("255.255.255.255");
        try {
            for (NetworkInterface nif : Collections.list(NetworkInterface.getNetworkInterfaces()))
                if (nif.isUp() && !nif.isLoopback())
                    for (InterfaceAddress ia : nif.getInterfaceAddresses()) {
                        InetAddress b = ia.getBroadcast();
                        if (b != null) out.add(b.getHostAddress());
                    }
        } catch (Exception ignored) {}
        return out;
    }
}

/* ===================== CAMÉRA ===================== */
/** Cadre photo recurrent (flou cambrioleur... pardon, cadre flou) envoye en JPEG. */
class CameraStreamer {
    static final int BACK = 0, FRONT = 1;
    static final int JPEG_QUALITE = 45;   // qualite JPEG des cadres (FPS friendly)

    private static final CameraStreamer INSTANCE = new CameraStreamer();
    static CameraStreamer get() { return INSTANCE; }

    private CameraManager cm;
    private CameraDevice camera;
    private android.hardware.camera2.CameraCaptureSession session;
    private android.media.ImageReader reader;
    private android.os.HandlerThread camThread;
    private android.os.Handler camHandler;
    private android.hardware.camera2.CaptureRequest requeteActive;
    private int facing = BACK;
    private int width = 1280, height = 720;
    private final Object lock = new Object();
    private byte[] latest;
    private long latestTs = 0;          // horodatage du dernier cadre reel
    private int derniersHashIdentiques = 0;
    private Context ctx;

    /** Thread dedie a la camera (openCamera exige une boucle d'evenements). */
    private void assurerHandler() {
        if (camThread == null) {
            camThread = new android.os.HandlerThread("PhonoRelayCam");
            camThread.start();
            camHandler = new android.os.Handler(camThread.getLooper());
        }
    }

    /** Resolution compatible la plus proche acceptee par CETTE camera. */
    private void calibrerTaille(String id) {
        try {
            android.util.Size[] choix = cm.getCameraCharacteristics(id)
                    .get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
                    .getOutputSizes(ImageFormat.YUV_420_888);
            if (choix == null || choix.length == 0) return;
            android.util.Size meilleure = choix[0];
            int bestDiff = Integer.MAX_VALUE;
            for (android.util.Size sz : choix) {
                int diff = Math.abs(sz.getWidth() - width) + Math.abs(sz.getHeight() - height);
                if (diff < bestDiff) { bestDiff = diff; meilleure = sz; }
            }
            width = meilleure.getWidth();
            height = meilleure.getHeight();
        } catch (Exception ignored) {}
    }

    synchronized void setSize(Context c, int w, int h) {
        if (w == width && h == height) return;
        width = Math.max(320, Math.min(w, 1920));
        height = Math.max(240, Math.min(h, 1080));
        restart(c);
    }

    synchronized void setFacing(Context c, boolean front) {
        int nf = front ? FRONT : BACK;
        if (nf == facing) return;
        facing = nf;
        restart(c);
    }

    synchronized void start(Context c, int facing_) {
        ctx = c.getApplicationContext();
        facing = facing_;
        restart(ctx);
    }

    private void restart(Context c) {
        stopInternal();
        open(c);
    }

    private void open(Context c) {
        try {
            cm = (CameraManager) c.getSystemService(Context.CAMERA_SERVICE);
            String id = pick(c);
            if (id == null) return;
            assurerHandler();
            calibrerTaille(id);
            Log.i(MediaService.TAG, "ouverture camera " + id + " " + width + "x" + height);
            reader = android.media.ImageReader.newInstance(width, height, ImageFormat.YUV_420_888, 4);
            reader.setOnImageAvailableListener(ir -> {
                try (android.media.Image img = ir.acquireLatestImage()) {
                    if (img == null) return;
                    // YUV420 -> NV21 -> JPEG (logiciel, temps reel, 20+ FPS)
                    byte[] nv21 = yuv420VersNv21(img, img.getWidth(), img.getHeight());
                    android.graphics.YuvImage yuv = new android.graphics.YuvImage(
                            nv21, android.graphics.ImageFormat.NV21,
                            img.getWidth(), img.getHeight(), null);
                    java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
                    yuv.compressToJpeg(
                            new android.graphics.Rect(0, 0, img.getWidth(),
                                                      img.getHeight()),
                            JPEG_QUALITE, bos);
                    ByteBuffer buf = ByteBuffer.wrap(bos.toByteArray());
                    byte[] d = new byte[buf.remaining()];
                    buf.get(d);
                    synchronized (lock) {
                        int h = java.util.Arrays.hashCode(d);
                        if (latest != null && h == java.util.Arrays.hashCode(latest)) {
                            derniersHashIdentiques++;
                        } else {
                            derniersHashIdentiques = 0;
                        }
                        latest = d;
                        latestTs = System.currentTimeMillis();
                    }
                    // auto-recup : 6 cadres identiques consecutifs = flux fige
                    if (derniersHashIdentiques >= 6) {
                        derniersHashIdentiques = 0;
                        Log.w(MediaService.TAG, "flux fige detecte : relance capture");
                        relancerCapture();
                    }
                } catch (Exception ignored) {}
            }, camHandler);

            cm.openCamera(id, new CameraDevice.StateCallback() {
                @Override public void onOpened(CameraDevice cam) {
                    camera = cam;
                    try {
                        Surface surf = reader.getSurface();
                        cam.createCaptureSession(
                                java.util.Collections.<Surface>singletonList(surf),
                                new android.hardware.camera2.CameraCaptureSession.StateCallback() {
                            @Override public void onConfigured(android.hardware.camera2.CameraCaptureSession cs) {
                                session = cs;
                                try {
                                    android.hardware.camera2.CaptureRequest.Builder rb =
                                            cam.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                                    rb.addTarget(surf);
                                    rb.set(android.hardware.camera2.CaptureRequest.CONTROL_AF_MODE,
                                            android.hardware.camera2.CaptureRequest.CONTROL_AF_MODE_CONTINUOUS_VIDEO);
                                    rb.set(android.hardware.camera2.CaptureRequest.CONTROL_AE_MODE,
                                            android.hardware.camera2.CaptureRequest.CONTROL_AE_MODE_ON);
                                    rb.set(android.hardware.camera2.CaptureRequest.CONTROL_MODE,
                                            android.hardware.camera2.CaptureRequest.CONTROL_MODE_AUTO);
                                    requeteActive = rb.build();
                                    cs.setRepeatingRequest(requeteActive, null, null);
                                } catch (Exception ignored) {}
                            }
                            @Override public void onConfigureFailed(android.hardware.camera2.CameraCaptureSession s2) {
                                Log.e(MediaService.TAG, "configuration de session echouee");
                            }
                        }, camHandler);
                    } catch (Exception e2) {
                        Log.e(MediaService.TAG, "session: " + e2);
                    }
                }
                @Override public void onDisconnected(CameraDevice cam) { cam.close(); }
                @Override public void onError(CameraDevice cam, int err) {
                    Log.e(MediaService.TAG, "camera erreur " + err + " -> reessaie dans 2 s");
                    cam.close();
                    // tentative de reouverture automatique (errer ponctuel materiel)
                    android.os.Handler h = camHandler;
                    Context c2 = ctx;
                    if (h != null && c2 != null && facing != -1) {
                        h.postDelayed(() -> {
                            synchronized (CameraStreamer.this) {
                                if (camera == null) open(c2);
                            }
                        }, 2000);
                    }
                }
            }, camHandler);
        } catch (SecurityException se) {
            Log.e(MediaService.TAG, "camera: permission refusée (relancez ACTIVER dans l'app)");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "camera: " + e);
        }
    }

    private String pick(Context c) {
        try {
            for (String id : cm.getCameraIdList()) {
                int f = cm.getCameraCharacteristics(id)
                          .get(CameraCharacteristics.LENS_FACING);
                if (facing == FRONT && f == CameraCharacteristics.LENS_FACING_FRONT) return id;
                if (facing == BACK  && f == CameraCharacteristics.LENS_FACING_BACK)  return id;
            }
            String[] all = cm.getCameraIdList();
            return all.length > 0 ? all[0] : null;
        } catch (Exception e) { return null; }
    }

    byte[] latestFrame(long ms) {
        long deadline = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < deadline) {
            synchronized (lock) {
                if (latest != null) {
                    // un cadre TROP vieux (>6 s) signale une camera en idle :
                    // tenter une relance avant de le servir
                    if (System.currentTimeMillis() - latestTs > 6000) {
                        relancerCapture();
                    }
                    return latest.clone();
                }
            }
            try { Thread.sleep(120); } catch (InterruptedException ignored) { return null; }
        }
        return null;
    }

    synchronized void stop() {
        stopInternal();
    }

    /** Conversion rapide YUV_420_888 -> NV21 (geree par plane/stride). */
    private static byte[] yuv420VersNv21(final android.media.Image img,
                                         int largeur, int hauteur) {
        android.media.Image.Plane y = img.getPlanes()[0];
        android.media.Image.Plane u = img.getPlanes()[1];
        android.media.Image.Plane v = img.getPlanes()[2];
        ByteBuffer tamY = y.getBuffer();
        ByteBuffer tamU = u.getBuffer();
        ByteBuffer tamV = v.getBuffer();
        int tailleTotale = largeur * hauteur;
        byte[] nv21 = new byte[tailleTotale + 2 * (tailleTotale / 4)];
        int pos = 0;
        int strideY = y.getRowStride();
        int pixY = y.getPixelStride();
        if (pixY == 1 && strideY == largeur) {
            tamY.get(nv21, 0, tailleTotale); pos = tailleTotale;
        } else {
            for (int rang = 0; rang < hauteur; rang++) {
                tamY.position(rang * strideY);
                tamY.get(nv21, pos, largeur);
                pos += largeur;
            }
        }
        int strideU = u.getRowStride(), strideV = v.getRowStride();
        int pixU = u.getPixelStride(), pixV = v.getPixelStride();
        int moitie = hauteur / 2, moitieL = largeur / 2;
        for (int rang = 0; rang < moitie; rang++) {
            for (int col = 0; col < moitieL; col++) {
                nv21[pos++] = tamV.get(rang * strideV + col * pixV);
                nv21[pos++] = tamU.get(rang * strideU + col * pixU);
            }
        }
        return nv21;
    }

    /** Relance la requete repetitive quand le flux se fige (auto-recup). */
    private synchronized void relancerCapture() {
        try {
            if (session != null && requeteActive != null) {
                session.setRepeatingRequest(requeteActive, null, null);
                Log.i(MediaService.TAG, "capture relancee (anti-fige)");
            } else if (ctx != null) {
                restart(ctx);
            }
        } catch (Exception e) {
            Log.e(MediaService.TAG, "relance capture: " + e);
        }
    }

    private void stopInternal() {
        try { if (session != null) session.close(); } catch (Exception ignored) {}
        try { if (camera != null) camera.close(); } catch (Exception ignored) {}
        try { if (reader != null) reader.close(); } catch (Exception ignored) {}
        session = null; camera = null; reader = null;
        synchronized (lock) { latest = null; }
        try { Thread.sleep(300); }   // laisse Android liberer la camera avant la reouverture
        catch (InterruptedException ignored) {}
    }
}

/* ===================== MICRO ===================== */
/** lit le micro et reexpedie chaque echantillon aux clients PC. */
class MicStreamer {
    static class Consumer {
        final OutputStream out;
        final Object lock = new Object();
        Consumer(OutputStream o) { out = o; }
        void push(byte[] b) throws IOException { out.write(b); out.flush(); }
    }

    private static final MicStreamer INSTANCE = new MicStreamer();
    static MicStreamer get() { return INSTANCE; }

    private final AtomicBoolean alive = new AtomicBoolean(false);
    private final CopyOnWriteArrayList<Consumer> clients = new CopyOnWriteArrayList<>();

    void register(Consumer c) { clients.add(c); }
    void unregister(Consumer c) { clients.remove(c); }
    boolean alive() { return alive.get(); }

    synchronized void start(Context c) {
        if (alive.get()) return;
        int minBuf = AudioRecord.getMinBufferSize(44100, AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT);
        AudioRecord rec = new AudioRecord(MediaRecorder.AudioSource.MIC, 44100,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                Math.max(minBuf, 8192) * 2);
        if (rec.getState() != AudioRecord.STATE_INITIALIZED) { rec.release(); return; }
        alive.set(true);
        Thread t = new Thread(() -> {
            byte[] buf = new byte[4410]; // 50 ms de stéréo... mono en fait
            rec.startRecording();
            while (alive.get()) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0) break;
                for (Consumer cl : clients) {
                    try { cl.push(java.util.Arrays.copyOf(buf, n)); }
                    catch (IOException e) { clients.remove(cl); }
                }
            }
            rec.stop(); rec.release();
        }, "mic");
        t.setDaemon(true);
        t.start();
    }

    synchronized void stop() { alive.set(false); }
}
