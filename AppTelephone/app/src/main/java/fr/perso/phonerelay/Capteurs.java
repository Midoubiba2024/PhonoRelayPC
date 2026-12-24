package fr.perso.phonerelay;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionManager;
import android.os.Handler;
import android.os.HandlerThread;
import android.telephony.PhoneStateListener;
import android.telephony.TelephonyManager;
import android.util.Log;
import android.view.Display;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Enregistrement automatique des appels (entrants et sortants). */
class CallRecorder {

    private MediaRecorder rec;
    private File fichierCourant;
    private boolean enregistre = false;
    private final Context ctx;
    private TelephonyManager tm;
    private final PhoneStateListener listener;

    CallRecorder(Context c) {
        ctx = c.getApplicationContext();
        listener = new PhoneStateListener() {
            @Override public void onCallStateChanged(int etat, String numero) {
                if (etat == TelephonyManager.CALL_STATE_OFFHOOK && !enregistre) {
                    demarrer();
                } else if ((etat == TelephonyManager.CALL_STATE_IDLE
                         || etat == TelephonyManager.CALL_STATE_RINGING) && enregistre) {
                    arreter();
                }
            }
        };
    }

    void demarrerEcoute() {
        try {
            tm = (TelephonyManager) ctx.getSystemService(Context.TELEPHONY_SERVICE);
            tm.listen(listener, PhoneStateListener.LISTEN_CALL_STATE);
            Log.i(MediaService.TAG, "ecoute des appels activee");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "listen appels: " + e);
        }
    }

    void stopperEcoute() {
        try { if (tm != null) tm.listen(listener, PhoneStateListener.LISTEN_NONE); }
        catch (Exception ignored) {}
        arreter();
    }

    private synchronized void demarrer() {
        File dossier = new File(ctx.getFilesDir(), "appels");
        dossier.mkdirs();
        String nom = "appel_" + new SimpleDateFormat(
                "yyyyMMdd_HHmmss", Locale.FRANCE).format(new Date()) + ".mp4";
        fichierCourant = new File(dossier, nom);
        // preferer l'audio d'appel systeme ; repli sur communication
        int[][] sources = {{MediaRecorder.AudioSource.VOICE_CALL}, {MediaRecorder.AudioSource.VOICE_COMMUNICATION}};
        for (int[] src : sources) {
            try {
                rec = new MediaRecorder();
                rec.setAudioSource(src[0]);
                rec.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
                rec.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
                rec.setAudioEncodingBitRate(96000);
                rec.setAudioSamplingRate(44100);
                rec.setOutputFile(fichierCourant.getAbsolutePath());
                rec.prepare();
                rec.start();
                enregistre = true;
                Log.i(MediaService.TAG, "enregistrement d'appel demarre (" + src[0] + ")");
                return;
            } catch (Exception e) {
                Log.w(MediaService.TAG, "source " + src[0] + " refusee: " + e.getMessage());
                try { rec.release(); } catch (Exception ignored) {}
                rec = null;
            }
        }
    }

    private synchronized void arreter() {
        if (!enregistre) return;
        enregistre = false;
        try { rec.stop(); } catch (Exception ignored) {}
        try { rec.release(); } catch (Exception ignored) {}
        rec = null;
        purger(50);
    }

    /** Garde au plus n enregistrements. */
    private void purger(int n) {
        File[] fs = dossier().listFiles();
        if (fs == null || fs.length <= n) return;
        java.util.Arrays.sort(fs, (a, b) -> Long.compare(a.lastModified(), b.lastModified()));
        for (int i = 0; i < fs.length - n; i++) fs[i].delete();
    }

    File dossier() {
        File d = new File(ctx.getFilesDir(), "appels");
        d.mkdirs();
        return d;
    }
}

/** Diffusion de l'ecran du telephone en JPEG (MediaProjection). */
class ScreenStreamer {

    private MediaProjection projection;
    private VirtualDisplay ecran;
    private android.media.ImageReader lecteur;
    private HandlerThread fils;
    private Handler handler;
    private final Object lock = new Object();
    private byte[] image;
    private Context ctx;

    void demarrer(Context c, int codeRetour, android.content.Intent donnees) {
        ctx = c.getApplicationContext();
        try {
            MediaProjectionManager mgr = (MediaProjectionManager)
                    ctx.getSystemService(Context.MEDIA_PROJECTION_SERVICE);
            projection = mgr.getMediaProjection(codeRetour, donnees);
            if (projection == null) return;
            projection.registerCallback(new MediaProjection.Callback() {
                @Override public void onStop() { arreter(); }
            }, null);
            Display aff = ((DisplayManager) ctx.getSystemService(Context.DISPLAY_SERVICE))
                    .getDisplay(Display.DEFAULT_DISPLAY);
            float dens = ctx.getResources().getDisplayMetrics().density;
            int largeur = Math.round(720 * dens / 2.6f);   // ~540px de large, lisible
            int hauteur = Math.round(largeur * aff.getHeight() / (float) aff.getWidth());

            fils = new HandlerThread("PhonoRelayScreen");
            fils.start();
            handler = new Handler(fils.getLooper());
            lecteur = android.media.ImageReader.newInstance(largeur, hauteur,
                    android.graphics.PixelFormat.RGBA_8888, 4);
            lecteur.setOnImageAvailableListener(l -> {
                try (android.media.Image im = l.acquireLatestImage()) {
                    if (im == null) return;
                    android.media.Image.Plane p = im.getPlanes()[0];
                    int w = im.getWidth(), h = im.getHeight();
                    int rowStride = p.getRowStride();
                    int pixelStride = p.getPixelStride();
                    Bitmap bmp;
                    if (rowStride == w * pixelStride) {
                        bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
                        bmp.copyPixelsFromBuffer(p.getBuffer());
                    } else {
                        // ligne memoire plus large que l'image utile : rogner proprement
                        Bitmap plein = Bitmap.createBitmap(rowStride / pixelStride, h,
                                                           Bitmap.Config.ARGB_8888);
                        plein.copyPixelsFromBuffer(p.getBuffer());
                        bmp = Bitmap.createBitmap(plein, 0, 0, w, h);
                    }
                    java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
                    if (!bmp.compress(Bitmap.CompressFormat.JPEG, 55, bos)) return;
                    synchronized (lock) { image = bos.toByteArray(); }
                } catch (Throwable t) {
                    Log.e(MediaService.TAG, "image ecran: " + t);
                }
            }, handler);
            ecran = projection.createVirtualDisplay("PhonoRelayEcran",
                    largeur, hauteur, Math.round(160 * dens / 2.6f),
                    DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR,
                    lecteur.getSurface(), null, handler);
            Log.i(MediaService.TAG, "diffusion d'ecran activee");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "ecran: " + e);
        }
    }

    boolean estActif() {
        return projection != null && ecran != null;
    }

    byte[] derniere(long ms) {
        long fin = System.currentTimeMillis() + ms;
        while (System.currentTimeMillis() < fin) {
            synchronized (lock) { if (image != null) return image.clone(); }
            try { Thread.sleep(150); } catch (InterruptedException ignored) { return null; }
        }
        return null;
    }

    void arreter() {
        try { if (ecran != null) ecran.release(); } catch (Exception ignored) {}
        try { if (lecteur != null) lecteur.close(); } catch (Exception ignored) {}
        try { if (projection != null) projection.stop(); } catch (Exception ignored) {}
        ecran = null; lecteur = null; projection = null;
        if (fils != null) fils.quitSafely();
        fils = null;
        synchronized (lock) { image = null; }
    }
}
