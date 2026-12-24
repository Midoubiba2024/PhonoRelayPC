package fr.perso.phonerelay;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Vigie periodique : si le service est eteint, il est relance automatiquement. */
public class WatchdogReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        boolean actif = serviceVivant(ctx);
        if (!actif && MediaService.hasPerms(ctx)) {
            ctx.startForegroundService(new Intent(ctx, MediaService.class));
        }
        replanifier(ctx);
    }

    static boolean serviceVivant(Context c) {
        android.app.ActivityManager am = (android.app.ActivityManager)
                c.getSystemService(Context.ACTIVITY_SERVICE);
        if (am == null) return false;
        for (android.app.ActivityManager.RunningServiceInfo s
                : am.getRunningServices(Integer.MAX_VALUE)) {
            if (MediaService.class.getName().equals(s.service.getClassName())) {
                return true;
            }
        }
        return false;
    }

    static void replanifier(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        Intent del = new Intent(c, WatchdogReceiver.class);
        PendingIntent pi = PendingIntent.getBroadcast(c, 777, del,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        long intervale = 10L * 60 * 1000;   // toutes les 10 minutes
        am.setInexactRepeating(AlarmManager.ELAPSED_REALTIME_WAKEUP,
                android.os.SystemClock.elapsedRealtime() + intervale,
                intervale, pi);
    }
}
