package fr.perso.phonerelay;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.PowerManager;
import android.util.Log;

/**
 * v20 réveil autonome : quand le service tourne (même en fond, écran éteint),
 * il PEUT être awake-partiel : PARTIAL_WAKE_LOCK tient le CPU actif.
 *
 * CE QUE LE PC peut faire pour réveiller :
 *  - Canal ADB : keyevent WAKEUP + swipe pour unlock — automatique complet.
 *  - Canal RADIO : le SERVICE PHP lui-même écoute déjà en fond (WakeLock),
 *    le téléphone n'a jamais besoin d'écran-allumé pour ECOUTER : le service
 *    va répondre aux HTTP en 2G/4G/WiFi (CPU s'éveille automatiquement pour
 *    chaque packet par Knock kernel).
 *
 * Donc côté TÉLÉPHONE : rien de plus à coder — le service EST le wake-agent.
 *
 * CE COMPONENT : expose aussi au service la possibilité d'allumer l'ÉCRAN
 * quand le PC le demande (option /cmd?wake_screen=1) : Force quantum :
 *   PowerManager.newWakeLock(SCREEN_BRIGHT_WAKE_LOCK | ACQUIRE_CAUSES_WAKEUP)
 */
public class ReveilEcran {

    /** Allume l'écran du téléphone pour X secondes (auto éteint après). */
    static void allumer(Context ctx, int secondes) {
        try {
            PowerManager pm = (PowerManager)
                    ctx.getSystemService(Context.POWER_SERVICE);
            PowerManager.WakeLock wl = pm.newWakeLock(
                    PowerManager.SCREEN_BRIGHT_WAKE_LOCK
                    | PowerManager.ACQUIRE_CAUSES_WAKEUP
                    | PowerManager.ON_AFTER_RELEASE,
                    "PhonoRelay:wakeUI");
            wl.acquire(secondes * 1000L);
            Log.i(MediaService.TAG, "ecran allumé dist. pour " + secondes + "s");
        } catch (Exception e) {
            Log.w(MediaService.TAG, "wake ecran: " + e);
        }
    }
}
