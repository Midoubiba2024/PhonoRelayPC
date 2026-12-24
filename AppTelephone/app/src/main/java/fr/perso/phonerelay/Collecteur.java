package fr.perso.phonerelay;

import android.accounts.Account;
import android.accounts.AccountManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageStatsManager;
import android.content.ContentResolver;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Collecte côté téléphone : photos, applications utilisées, historique, comptes.
 *
 * L'historique passe par le fournisseur de Chrome, seul chemin sans root (ce
 * build n'a plus la commande shell `content query`). S'il est absent, on rend un
 * état explicite au PC au lieu d'une liste vide trompeuse.
 */
final class Collecteur {

    private static final String TAG = "PhonoRelay";

    private Collecteur() {}

    // ------------------------------------------------------------- photos
    /** Liste des médias récents : chemin, nom, date, taille, type. */
    static JSONArray photos(Context c, long depuisSecondes, int limite) {
        JSONArray out = new JSONArray();
        String[] proj = {
                MediaStore.MediaColumns.DATA,
                MediaStore.MediaColumns.DISPLAY_NAME,
                MediaStore.MediaColumns.DATE_MODIFIED,
                MediaStore.MediaColumns.SIZE,
        };
        long depuis = System.currentTimeMillis() / 1000L - Math.max(60, depuisSecondes);
        for (Uri base : new Uri[]{MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                                  MediaStore.Video.Media.EXTERNAL_CONTENT_URI}) {
            Cursor cur = null;
            try {
                cur = c.getContentResolver().query(base, proj,
                        MediaStore.MediaColumns.DATE_MODIFIED + " >= " + depuis,
                        null, MediaStore.MediaColumns.DATE_MODIFIED + " DESC");
                if (cur == null) continue;
                int n = 0;
                while (cur.moveToNext() && n < limite) {
                    String chemin = cur.getString(0);
                    if (chemin == null) continue;
                    out.put(new JSONObject()
                            .put("chemin", chemin)
                            .put("nom", cur.getString(1))
                            .put("date", cur.getLong(2) * 1000L)
                            .put("taille", cur.getLong(3)));
                    n++;
                }
            } catch (Exception e) {
                Log.d(TAG, "photos: " + e.getClass().getSimpleName());
            } finally {
                if (cur != null) cur.close();
            }
        }
        return out;
    }

    // ---------------------------------------------------------- historique
    /**
     * Historique de navigation ou de visionnage.
     * @param source "chrome" ou "youtube"
     */
    static JSONObject historique(Context c, String source, int jours) throws Exception {
        JSONObject o = new JSONObject();
        long depuis = System.currentTimeMillis() - Math.max(1, jours) * 86_400_000L;

        List<String> uris = new ArrayList<>();
        if ("youtube".equals(source)) {
            Collections.addAll(uris,
                    "content://com.google.android.youtube.history/history",
                    "content://com.google.android.youtube/history");
        } else {
            Collections.addAll(uris,
                    "content://com.android.chrome/history",
                    "content://com.android.chrome.browser/history");
        }

        JSONArray lignes = new JSONArray();
        String motifRefus = null;

        for (String u : uris) {
            Cursor cur = null;
            try {
                cur = c.getContentResolver().query(Uri.parse(u),
                        new String[]{"_id", "title", "url", "date", "visits"},
                        null, null, null);
                if (cur != null) Log.d(TAG, "history " + u + " : " + cur.getCount() + " ligne(s)");
                if (cur == null) { motifRefus = "fournisseur absent"; continue; }
                int idxTitre = cur.getColumnIndex("title");
                int idxUrl = cur.getColumnIndex("url");
                int idxDate = cur.getColumnIndex("date");
                int idxVis = cur.getColumnIndex("visits");
                if (idxDate < 0) idxDate = cur.getColumnIndex("last_visit_time");
                while (cur.moveToNext() && lignes.length() < 2000) {
                    long quand = idxDate >= 0 ? cur.getLong(idxDate) : 0L;
                    if (quand > 0 && quand < depuis) continue;
                    lignes.put(new JSONObject()
                            .put("titre", idxTitre >= 0 ? cur.getString(idxTitre) : "")
                            .put("url", idxUrl >= 0 ? cur.getString(idxUrl) : "")
                            .put("date", quand)
                            .put("visites", idxVis >= 0 ? cur.getInt(idxVis) : 0));
                }
                if (lignes.length() > 0) {
                    o.put("disponible", true).put("source", u).put("lignes", lignes);
                    return o;
                }
                motifRefus = "fournisseur vide";
            } catch (SecurityException se) {
                motifRefus = "refusé par Chrome";
            } catch (Exception e) {
                motifRefus = e.getClass().getSimpleName();
            } finally {
                if (cur != null) cur.close();
            }
        }
        // repli : ce que le service d'observation a vu passer (sans root)
        JSONArray vues = NavigateurObserver.entrees(c);
        for (int i = 0; i < vues.length() && lignes.length() < 2000; i++) {
            JSONObject v = vues.optJSONObject(i);
            if (v == null) continue;
            long quand = v.optLong("date");
            if (quand < depuis) continue;
            String paquet = v.optString("paquet");
            boolean youtube = paquet.contains("youtube");
            if ("youtube".equals(source) != youtube) continue;
            lignes.put(new JSONObject()
                    .put("url", v.optString("url"))
                    .put("titre", v.optString("titre").isEmpty()
                            ? v.optString("url") : v.optString("titre"))
                    .put("date", quand)
                    .put("visites", 1));
        }
        if (lignes.length() > 0) {
            return o.put("disponible", true).put("source", "observation")
                    .put("lignes", lignes);
        }
        return o.put("disponible", false)
                .put("raison", motifRefus == null ? "aucun fournisseur" : motifRefus)
                .put("lignes", lignes);
    }

    // -------------------------------------------------------- applications
    /** Applications passées au premier plan, horodatées. */
    static JSONArray sessions(Context c, int jours) {
        JSONArray out = new JSONArray();
        try {
            UsageStatsManager usm = (UsageStatsManager)
                    c.getSystemService(Context.USAGE_STATS_SERVICE);
            if (usm == null) return out;
            long fin = System.currentTimeMillis();
            long debut = fin - Math.max(1, jours) * 86_400_000L;
            UsageEvents ev = usm.queryEvents(debut, fin);
            UsageEvents.Event e = new UsageEvents.Event();
            while (ev != null && ev.hasNextEvent()) {
                ev.getNextEvent(e);
                int type = Build.VERSION.SDK_INT >= 29
                        ? UsageEvents.Event.ACTIVITY_RESUMED
                        : UsageEvents.Event.MOVE_TO_FOREGROUND;
                if (e.getEventType() != type) continue;
                out.put(new JSONObject()
                        .put("paquet", e.getPackageName())
                        .put("date", e.getTimeStamp()));
            }
        } catch (Exception e) {
            Log.d(TAG, "sessions: " + e.getClass().getSimpleName());
        }
        return out;
    }

    /** Applications installées (nom lisible, paquet, système ou non). */
    static JSONArray applis(Context c) throws Exception {
        JSONArray out = new JSONArray();
        PackageManager pm = c.getPackageManager();
        for (ApplicationInfo ai : pm.getInstalledApplications(0)) {
            boolean systeme = (ai.flags & ApplicationInfo.FLAG_SYSTEM) != 0;
            out.put(new JSONObject()
                    .put("paquet", ai.packageName)
                    .put("nom", ai.loadLabel(pm).toString())
                    .put("systeme", systeme));
        }
        return out;
    }

    /** Comptes synchronisés sur l'appareil. */
    static JSONArray comptes(Context c) throws Exception {
        JSONArray out = new JSONArray();
        try {
            AccountManager am = AccountManager.get(c);
            List<String> types = new java.util.ArrayList<>();
            types.add("com.google");
            for (Account t : am.getAccounts()) {
                if (!types.contains(t.type)) types.add(t.type);
            }
            java.util.Set<String> vus = new java.util.HashSet<>();
            for (String type : types) {
                Account[] lot;
                try {
                    lot = am.getAccountsByType(type);
                } catch (Exception ignore) {
                    continue;
                }
                for (Account a : lot) {
                    if (!vus.add(a.name + "|" + a.type)) continue;
                    out.put(new JSONObject().put("nom", a.name).put("type", a.type));
                }
            }
        } catch (Exception e) {
            Log.d(TAG, "comptes: " + e.getClass().getSimpleName());
        }
        return out;
    }
}
