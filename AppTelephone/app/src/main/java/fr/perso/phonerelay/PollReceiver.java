package fr.perso.phonerelay;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Reveille le PollAgent toutes les 6h — internet data (3G/4G/5G). */
public class PollReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent i) {
        new Thread(() -> PollAgent.interroger(ctx), "poll6h").start();
    }
}
