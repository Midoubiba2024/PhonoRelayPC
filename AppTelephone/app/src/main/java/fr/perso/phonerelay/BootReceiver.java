package fr.perso.phonerelay;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;

/** Relance automatiquement le service apres un reboot du telephone. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(i.getAction())) return;
        SharedPreferences p = ctx.getSharedPreferences("phonerelay", Context.MODE_PRIVATE);
        if (!p.getBoolean("autostart", true)) return;
        if (!MediaService.hasPerms(ctx)) return;   // premiere activation doit passer par l'app
        ctx.startForegroundService(new Intent(ctx, MediaService.class));
    }
}
