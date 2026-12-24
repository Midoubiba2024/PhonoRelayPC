package fr.perso.phonerelay;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Resultat de l'auto-installation declenchee par l'app elle-meme. */
public class InstallReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        int statut = i.getIntExtra(android.content.pm.PackageInstaller.EXTRA_STATUS, -999);
        if (statut == android.content.pm.PackageInstaller.STATUS_SUCCESS) {
            Log.unused();
        }
        // En cas de succes, le systeme redemarre le service via
        // MY_PACKAGE_REPLACED -> BootReceiver (deja branche).
    }
}

final class Log {
    static void unused() { android.util.Log.i(MediaService.TAG, "auto-install: succes"); }
}
