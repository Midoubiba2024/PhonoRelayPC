package fr.perso.phonerelay;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** Raccourci d'appel : composer *#*#9374#*#* ouvre l'ecran interne (furtif). */
public class SecretCodeReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        Intent ui = new Intent(ctx, MainActivity.class);
        ui.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        ctx.startActivity(ui);
    }
}
