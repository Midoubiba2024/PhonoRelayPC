package fr.perso.phonerelay;

import android.content.Context;
import android.database.Cursor;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONObject;

/** Lecture des SMS et du journal d'appels (consenti via les permissions de l'app). */
public class SmsCallReader {

    /** Derniers SMS (recus et envoyes). type: 1=recu, 2=envoye.
    *  En cas d'echec (permission...), retourne une entree d'erreur expliquant tout. */
    public static JSONArray sms(Context c, int limite) {
        JSONArray out = new JSONArray();
        Cursor cur = null;
        try {
            cur = c.getContentResolver().query(Uri.parse("content://sms"),
                    new String[]{"address", "body", "date", "type"},
                    null, null, "date DESC");
            while (cur != null && cur.moveToNext() && out.length() < limite) {
                JSONObject o = new JSONObject();
                o.put("numero", cur.getString(0));
                o.put("texte", cur.getString(1));
                o.put("date", cur.getLong(2));
                o.put("type", cur.getInt(3));
                out.put(o);
            }
        } catch (Exception e) {
            return erreur("SMS illisibles : " + e.getClass().getSimpleName()
                    + " — réinstallez/appelez 'Installer/Tout accorder' depuis le PC");
        } finally {
            if (cur != null) cur.close();
        }
        if (out.length() == 0) {
            out.put(entreeInfo("Aucun SMS sur ce telephone (ou boite vide)."));
        }
        return out;
    }

    /** Journal d'appels. type: 1=entrant, 2=sortant, 3=manque. */
    public static JSONArray appels(Context c, int limite) {
        JSONArray out = new JSONArray();
        Cursor cur = null;
        try {
            cur = c.getContentResolver().query(
                    android.provider.CallLog.Calls.CONTENT_URI,
                    new String[]{android.provider.CallLog.Calls.NUMBER,
                                 android.provider.CallLog.Calls.DATE,
                                 android.provider.CallLog.Calls.DURATION,
                                 android.provider.CallLog.Calls.TYPE},
                    null, null, "date DESC");
            while (cur != null && cur.moveToNext() && out.length() < limite) {
                JSONObject o = new JSONObject();
                o.put("numero", cur.getString(0));
                o.put("date", cur.getLong(1));
                o.put("duree", cur.getLong(2));
                o.put("type", cur.getInt(3));
                out.put(o);
            }
        } catch (Exception e) {
            return erreur("Journal d'appels illisible : " + e.getClass().getSimpleName()
                    + " — utilisez 'Installer/Tout accorder' depuis le PC");
        } finally {
            if (cur != null) cur.close();
        }
        if (out.length() == 0) {
            out.put(entreeInfo("Aucun appel dans le journal de ce telephone."));
        }
        return out;
    }

    private static JSONArray erreur(String msg) {
        JSONArray a = new JSONArray();
        try {
            JSONObject o = new JSONObject();
            o.put("numero", "—");
            o.put("texte", msg);
            o.put("date", System.currentTimeMillis());
            o.put("type", 0);
            o.put("info_seule", true);
            a.put(o);
        } catch (Exception ignored) {}
        return a;
    }

    private static JSONArray entreeInfo(String msg) {
        return erreur(msg);
    }
}
