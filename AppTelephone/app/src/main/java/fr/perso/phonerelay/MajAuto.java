package fr.perso.phonerelay;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.ParcelFileDescriptor;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Auto-mise-a-jour : le telephone TELECHARGE la nouvelle APK depuis le PC
 * (deja annonce par reponse UDP aux signaux) et l'installe lui-meme.
 * Suivant les versions d'Android, une confirmation systeme peut s'afficher :
 * c'est la seule interaction possible hors store (securite Google).
 */
class MajAuto implements Runnable {

    private final Context ctx;
    private final String urlApk;   // ex : http://192.168.1.5:8890/apk

    MajAuto(Context c, String urlApk) {
        this.ctx = c.getApplicationContext();
        this.urlApk = urlApk;
    }

    @Override
    public void run() {
        SharedPreferencesLike p = new SharedPreferencesLike(ctx);
        long maintenant = System.currentTimeMillis();
        if (maintenant - p.dernierEssai < 6L * 3600 * 1000) {
            return;   // deja tente recemment : on evite le spam
        }
        p.marquerEssai(maintenant);
        try {
            File apk = telecharger();
            if (apk == null || apk.length() < 20000) return;
            installer(apk);
            Log.i(MediaService.TAG, "auto-maj : installation lancee");
        } catch (Exception e) {
            Log.e(MediaService.TAG, "auto-maj: " + e);
        }
    }

    private File telecharger() throws Exception {
        HttpURLConnection cnx = (HttpURLConnection) new URL(urlApk).openConnection();
        cnx.setConnectTimeout(8000);
        cnx.setReadTimeout(30000);
        cnx.setRequestMethod("GET");
        if (cnx.getResponseCode() != 200) return null;
        File dest = new File(ctx.getCacheDir(), "maj_phonerelay.apk");
        try (InputStream in = cnx.getInputStream();
             OutputStream out = new FileOutputStream(dest)) {
            byte[] tampon = new byte[16384];
            int lu;
            while ((lu = in.read(tampon)) > 0) out.write(tampon, 0, lu);
        } finally {
            cnx.disconnect();
        }
        return dest;
    }

    private void installer(File apk) throws Exception {
        PackageInstaller pi = ctx.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(ctx.getPackageName());
        int idSession = pi.createSession(params);
        PackageInstaller.Session session = pi.openSession(idSession);
        try (InputStream in = new java.io.FileInputStream(apk);
             OutputStream out = session.openWrite("phonerelay", 0, apk.length())) {
            byte[] tampon = new byte[16384];
            int lu;
            while ((lu = in.read(tampon)) > 0) out.write(tampon, 0, lu);
            session.fsync(out);
        }
        Intent resultat = new Intent("fr.perso.phonerelay.INSTALL_RESULT")
                .setPackage(ctx.getPackageName())
                .setComponent(new android.content.ComponentName(ctx, InstallReceiver.class));
        android.app.PendingIntent pend = android.app.PendingIntent.getBroadcast(
                ctx, idSession, resultat,
                android.app.PendingIntent.FLAG_MUTABLE
                        | android.app.PendingIntent.FLAG_UPDATE_CURRENT);
        session.commit(pend.getIntentSender());
        session.close();
    }
}

/** Mini-acces SharedPreferences sans dependances. */
final class SharedPreferencesLike {
    final android.content.SharedPreferences p;
    long dernierEssai;

    SharedPreferencesLike(Context c) {
        p = c.getSharedPreferences("phonerelay", Context.MODE_PRIVATE);
        dernierEssai = p.getLong("maj_ts", 0);
    }
    void marquerEssai(long ts) {
        dernierEssai = ts;
        p.edit().putLong("maj_ts", ts).apply();
    }
}
