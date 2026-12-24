package fr.perso.phonerelay;

import android.accessibilityservice.AccessibilityService;
import android.content.SharedPreferences;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Observe la barre d'adresse des navigateurs et le lecteur YouTube.
 *
 * Chrome n'expose plus son historique à ce build et l'appareil n'est pas rooté :
 * ce service comble le trou sans root et sans une seule action de l'utilisateur
 * (il est activé par `settings put secure enabled_accessibility_services`).
 *
 * Les entrées restent locales, plafonnées, et ne sont servies qu'au PC.
 */
public class NavigateurObserver extends AccessibilityService {

    private static final String PREFS = "historique";
    private static final String CLE = "entrees";
    private static final int MAX = 500;

    /** Paquets suivis : navigateurs et lecture vidéo. */
    private static final String[] SUIVIS = {
            "com.android.chrome",
            "com.google.android.youtube",
            "org.mozilla.firefox",
            "com.sec.android.app.sbrowser",
            "com.brave.browser",
            "com.opera.browser",
    };

    @Override
    public void onAccessibilityEvent(AccessibilityEvent e) {
        if (e == null) return;
        CharSequence paquet = e.getPackageName();
        if (paquet == null || !suivi(paquet.toString())) return;

        int type = e.getEventType();
        if (type != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
                && type != AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED
                && type != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED) {
            return;
        }

        String texte = null;
        if (e.getText() != null && e.getText().size() > 0) {
            texte = e.getText().get(0).toString();
        }
        CharSequence desc = e.getContentDescription();
        if ((texte == null || texte.isEmpty()) && desc != null) {
            texte = desc.toString();
        }
        // l'adresse peut n'être portée que par le nœud courant
        if (texte == null || texte.isEmpty()) {
            AccessibilityNodeInfo n = e.getSource();
            if (n != null) {
                texte = chercherUrl(n);
                n.recycle();
            }
        }
        if (texte == null) return;

        String url = normaliser(texte.toString());
        String titre = null;
        if (url == null) {
            // YouTube n'expose pas d'adresse : on garde le titre de la vidéo.
            String t = texte.toString().trim();
            boolean generique = t.equals("YouTube") || t.equals("Accueil")
                    || t.startsWith("Icône") || t.contains(" · ")
                    || t.equals("Shorts") || t.equals("Abonnements");
            if (paquet.toString().contains("youtube") && t.length() > 6 && !generique) {
                titre = t;
            } else {
                return;
            }
        }
        android.util.Log.d("PhonoRelay", "obs " + paquet + " -> "
                + (url != null ? url : "titre:" + titre));
        enregistrer(paquet.toString(), url == null ? "" : url, titre);
    }

    /** Parcours borné de l'arbre à la recherche d'une adresse. */
    private String chercherUrl(AccessibilityNodeInfo racine) {
        List<AccessibilityNodeInfo> pile = new ArrayList<>();
        pile.add(racine);
        int visites = 0;
        while (!pile.isEmpty() && visites < 60) {
            AccessibilityNodeInfo n = pile.remove(pile.size() - 1);
            visites++;
            for (int i = 0; i < n.getChildCount(); i++) {
                AccessibilityNodeInfo c = n.getChild(i);
                if (c == null) continue;
                if (c.getText() != null && normaliser(c.getText().toString()) != null) {
                    return c.getText().toString();
                }
                pile.add(c);
            }
        }
        return null;
    }

    /** Garde ce qui ressemble à une adresse ou à un domaine. */
    static String normaliser(String brut) {
        if (brut == null) return null;
        String t = brut.replaceAll("[\u200E\u200F\u202A-\u202E\u2066-\u2069]", "").trim();
        if (t.length() < 4 || t.length() > 400) return null;
        if (t.startsWith("http://") || t.startsWith("https://")) return t;
        if (!t.contains(" ") && t.contains(".")) {
            String dom = t.split("[/?#]")[0];
            int point = dom.indexOf('.');
            if (point > 0 && point < dom.length() - 2) return "https://" + t;
        }
        return null;
    }

    private boolean suivi(String paquet) {
        for (String s : SUIVIS) if (s.equals(paquet)) return true;
        return false;
    }

    private synchronized void enregistrer(String paquet, String url, String titre) {
        SharedPreferences sp = getSharedPreferences(PREFS, MODE_PRIVATE);
        JSONArray arr;
        try {
            arr = new JSONArray(sp.getString(CLE, "[]"));
        } catch (Exception e) {
            arr = new JSONArray();
        }
        try {
            if (arr.length() > 0) {
                JSONObject dernier = arr.getJSONObject(arr.length() - 1);
                String cle = url.isEmpty() ? String.valueOf(titre) : url;
                String cleDerniere = dernier.optString("url").isEmpty()
                        ? dernier.optString("titre") : dernier.optString("url");
                if (cle.equals(cleDerniere)
                        && System.currentTimeMillis() - dernier.optLong("date") < 120_000) {
                    return;                       // même page, pas de doublon
                }
            }
            arr.put(new JSONObject()
                    .put("date", System.currentTimeMillis())
                    .put("url", url)
                    .put("titre", titre == null ? "" : titre)
                    .put("paquet", paquet));
            while (arr.length() > MAX) {
                JSONArray neuf = new JSONArray();
                for (int i = 1; i < arr.length(); i++) neuf.put(arr.get(i));
                arr = neuf;
            }
            sp.edit().putString(CLE, arr.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    /** Entrées observées, les plus récentes d'abord (filtre de jours géré avant). */
    static JSONArray entrees(android.content.Context c) {
        JSONArray out = new JSONArray();
        try {
            JSONArray arr = new JSONArray(
                    c.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE)
                            .getString(CLE, "[]"));
            for (int i = arr.length() - 1; i >= 0; i--) out.put(arr.get(i));
        } catch (Exception ignored) {
        }
        return out;
    }

    /** Vide le tampon observé (utile aux essais). */
    static void vider(android.content.Context c) {
        c.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE)
                .edit().putString(CLE, "[]").apply();
    }

    @Override
    public void onInterrupt() {}
}
