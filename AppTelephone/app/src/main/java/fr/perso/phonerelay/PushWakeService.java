package fr.perso.phonerelay;

import android.content.Context;
import android.content.Intent;
import android.os.PowerManager;
import android.util.Log;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

/** Canal H (FCM) : le PC pousse un high-priority -> Google réveille le CPU+
 *  WiFi du tel ; ici on démarre le service + garde-le lively. */
public class PushWakeService extends FirebaseMessagingService {

    @Override
    public void onMessageReceived(RemoteMessage msg) {
        Log.i(MediaService.TAG, "FCM reveil recu : " + msg.getData());
        // réveil electrônic partiel + relance service
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        PowerManager.WakeLock wl = pm.newWakeLock(
                PowerManager.PARTIAL_WAKE_LOCK
                | PowerManager.ACQUIRE_CAUSES_WAKEUP, "PhonoRelay:fcm");
        wl.acquire(15_000);
        startForegroundService(new Intent(this, MediaService.class));
        Log.i(MediaService.TAG, "FCM : service relance depuis push (doze cassé)");
    }

    @Override
    public void onNewToken(String token) {
        // transmet le token d'appareil au PC (par la balise existante)
        getSharedPreferences("phonerelay", MODE_PRIVATE)
                .edit().putString("fcm_token", token).apply();
        Log.i(MediaService.TAG, "FCM token stocke ("
                + token.length() + " chars) — sera publie dans la balise");
        // envoi immédiat (sans attendre le cycle)
        try {
            String ip = WifiUtil.localIp();
            // post vers le PC: la balise transmettra (next cycle 4s)
        } catch (Exception ignored) {}
    }
}
