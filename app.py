import streamlit as st
from supabase import create_client, Client
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pandas as pd

st.set_page_config(
    page_title="Lâche ton Prono",
    page_icon="🤾",
    layout="centered",
    initial_sidebar_state="collapsed"
)

@st.cache_resource
def get_supabase() -> Client:
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

supabase = get_supabase()
tz_fr = ZoneInfo("Europe/Paris")

st.title("🤾 Lâche ton Prono 🍻")

res_match = supabase.table("matchs").select("*").eq("statut", "A venir").order("date_match").limit(1).execute()

if not res_match.data:
    st.info("Aucun match à venir programmé.")
    st.stop()

match = res_match.data[0]
match_id_public, code, adversaire = match["id"], match["code_match"], match["adversaire"]

NB_MIN = 11
nb_max_public = 14 if str(code).startswith("CDF") else 12

st.subheader(f"Prochain match : {code} vs {adversaire}")

if match.get("date_match"):
    date_str = match["date_match"].replace("Z", "+00:00")
    date_match = datetime.fromisoformat(date_str).astimezone(tz_fr)
    date_limite = (date_match - timedelta(days=3)).replace(hour=20, minute=0, second=0, microsecond=0)
    st.write(f"⏳ **Clôture des pronos :** {date_limite.strftime('%d/%m/%Y à %H:%M')}")
    verrouille = datetime.now(tz_fr) > date_limite
else:
    st.write("⏳ **Clôture des pronos :** Date non fixée")
    verrouille = False

res_joueurs = supabase.table("joueurs").select("nom").order("nom").execute()
liste_joueurs = [j["nom"] for j in res_joueurs.data]

st.divider()

with st.sidebar:
    with st.expander("⚙️ Administration du jeu"):
        mdp = st.text_input("Mot de passe secret :", type="password")

        if mdp == st.secrets.get("ADMIN_PASSWORD", ""):
            st.success("🔓 Mode Administrateur activé")

            tous_les_matchs = supabase.table("matchs").select("id, code_match, adversaire, statut").order("date_match").execute().data
            choix_matchs = {f"{m['code_match']} vs {m['adversaire']} ({m['statut']})": m['id'] for m in tous_les_matchs}

            nom_match_admin = st.selectbox("Sélectionne le match à traiter :", options=list(choix_matchs.keys()))
            id_match_admin = choix_matchs[nom_match_admin]

            match_admin = next(m for m in tous_les_matchs if m['id'] == id_match_admin)
            nb_max_admin = 14 if str(match_admin['code_match']).startswith("CDF") else 12

            st.write(f"Renseigne entre **{NB_MIN} et {nb_max_admin} joueurs** alignés pour CE match :")
            compo_officielle = st.multiselect("La composition officielle :", options=liste_joueurs)

            if st.button("Valider le match et calculer les points", type="primary"):
                if not (NB_MIN <= len(compo_officielle) <= nb_max_admin):
                    st.warning(f"⚠️ Tu dois sélectionner entre {NB_MIN} et {nb_max_admin} joueurs (Tu en as coché {len(compo_officielle)}).")
                else:
                    supabase.table("matchs").update({
                        "compo_officielle": compo_officielle,
                        "statut": "TERMINE"
                    }).eq("id", id_match_admin).execute()

                    pronos = supabase.table("pronostics").select("id, joueurs_choisis").eq("match_id", id_match_admin).execute()
                    set_officiel = set(compo_officielle)

                    for prono in pronos.data:
                        set_prono = set(prono["joueurs_choisis"] or [])
                        bons_choix = set_prono.intersection(set_officiel)
                        points_obtenus = len(bons_choix)

                        # Bonus uniquement si l'ensemble choisi correspond exactement à la compo officielle
                        if set_prono == set_officiel:
                            points_obtenus += 3

                        supabase.table("pronostics").update({
                            "points": points_obtenus
                        }).eq("id", prono["id"]).execute()

                    st.success("✅ Match clôturé ! Les points ont été calculés avec succès.")
                    st.rerun()
        elif mdp:
            st.error("⛔ Mot de passe incorrect.")

tab_prono, tab_recap, tab_classement = st.tabs(["📝 Mon prono", "👀 L'équipe", "🏆 Classement"])

with tab_prono:
    if verrouille:
        st.error("⛔ Les pronostics pour ce match sont désormais clôturés.")
    else:
        with st.form("prono_form"):
            nom_pote = st.selectbox("Qui es-tu ?", options=["-- Sélectionne ton nom --"] + liste_joueurs)
            selection = st.multiselect(f"Sélectionne entre {NB_MIN} et {nb_max_public} joueurs :", options=liste_joueurs)

            submit = st.form_submit_button("Valider mon prono 🚀", type="primary")

            if submit:
                if nom_pote == "-- Sélectionne ton nom --":
                    st.warning("⚠️ Tu dois sélectionner ton nom dans la liste.")
                elif not (NB_MIN <= len(selection) <= nb_max_public):
                    st.warning(f"⚠️ Tu dois sélectionner entre {NB_MIN} et {nb_max_public} joueurs (Tu en as coché {len(selection)}).")
                else:
                    existant = supabase.table("pronostics").select("id").eq("match_id", match_id_public).eq("nom_pote", nom_pote).execute()
                    if existant.data:
                        id_prono = existant.data[0]["id"]
                        supabase.table("pronostics").update({
                            "joueurs_choisis": selection,
                            "created_at": datetime.now(tz_fr).isoformat()
                        }).eq("id", id_prono).execute()
                        st.success("✅ Ton prono a été mis à jour avec succès !")
                    else:
                        supabase.table("pronostics").insert({
                            "nom_pote": nom_pote,
                            "match_id": match_id_public,
                            "joueurs_choisis": selection
                        }).execute()
                        st.success("✅ Ton prono a été enregistré !")
                    st.balloons()

with tab_recap:
    st.write("### Pronos validés pour ce match")
    res_pronos = supabase.table("pronostics").select("nom_pote, joueurs_choisis").eq("match_id", match_id_public).execute()

    if res_pronos.data:
        df_recap = pd.DataFrame(res_pronos.data)
        df_recap["Joueurs"] = df_recap["joueurs_choisis"].apply(lambda x: ", ".join(x))
        st.dataframe(df_recap[["nom_pote", "Joueurs"]].rename(columns={"nom_pote": "Pronostiqueur"}), hide_index=True)
    else:
        st.info("Aucun prono déposé pour le moment.")

with tab_classement:
    matchs_termines = supabase.table("matchs").select("id, code_match, adversaire, compo_officielle").eq("statut", "TERMINE").order("date_match").execute().data

    options_affichage = ["Classement Général"] + [f"{m['code_match']} vs {m['adversaire']}" for m in matchs_termines]
    choix_vue = st.selectbox("Affichage :", options_affichage)

    st.subheader(choix_vue)

    if choix_vue == "Classement Général":
        all_pronos = supabase.table("pronostics").select("match_id, nom_pote, points, joueurs_choisis").execute()
        if all_pronos.data:
            compos_par_match = {
                m["id"]: set(m["compo_officielle"]) if isinstance(m.get("compo_officielle"), list) else None
                for m in matchs_termines
            }

            def est_couronne(row):
                compo_set = compos_par_match.get(row["match_id"])
                if not compo_set or not isinstance(row.get("joueurs_choisis"), list):
                    return 0
                return 1 if set(row["joueurs_choisis"]) == compo_set else 0

            df_class = pd.DataFrame(all_pronos.data)
            df_class["Couronnes 👑"] = df_class.apply(est_couronne, axis=1)

            df_class = df_class.groupby("nom_pote").agg(
                Points=("points", "sum"),
                Couronnes=("Couronnes 👑", "sum")
            ).reset_index()

            df_class = df_class.sort_values(by=["Points", "Couronnes"], ascending=[False, False]).reset_index(drop=True)
            df_class.index += 1

            df_class_display = df_class.rename(columns={
                "nom_pote": "Joueur",
                "Couronnes": "Couronnes 👑"
            })
            st.dataframe(df_class_display, use_container_width=True)
        else:
            st.info("Aucun point n'a encore été distribué.")

    else:
        match_selectionne = next(m for m in matchs_termines if f"{m['code_match']} vs {m['adversaire']}" == choix_vue)
        id_m = match_selectionne['id']
        compo_off = match_selectionne.get('compo_officielle', [])
        set_compo_off = set(compo_off) if isinstance(compo_off, list) else set()

        if compo_off:
            st.success(f"✅ **Composition Officielle ({len(compo_off)} joueurs) :** {', '.join(compo_off)}")
        else:
            st.warning("⚠️ La composition officielle n'a pas été trouvée pour ce match.")

        pronos_journee = supabase.table("pronostics").select("nom_pote, points, joueurs_choisis").eq("match_id", id_m).execute()

        if pronos_journee.data:
            df_j = pd.DataFrame(pronos_journee.data)
            df_j["Son Prono"] = df_j["joueurs_choisis"].apply(lambda x: ", ".join(x) if isinstance(x, list) else "")
            df_j["est_exact"] = df_j["joueurs_choisis"].apply(
                lambda x: bool(set_compo_off) and isinstance(x, list) and set(x) == set_compo_off
            )

            df_j = df_j.sort_values(by="points", ascending=False).reset_index(drop=True)
            df_j.index += 1

            min_pts = df_j["points"].min()

            def attribuer_mention(row):
                if row["est_exact"]:
                    return "👑 Sans-faute !"
                elif row["points"] == min_pts:
                    return "🍻 Paye ton Pack !"
                else:
                    return ""

            df_j["Mention"] = df_j.apply(attribuer_mention, axis=1)
            df_j_display = df_j[["nom_pote", "points", "Son Prono", "Mention"]].rename(columns={"nom_pote": "Joueur", "points": "Points"})

            def highlight_rows(row):
                if row["Mention"] == "👑 Sans-faute !":
                    return ['background-color: #90EE90; color: #000000; font-weight: bold'] * len(row)
                elif row["Mention"] == "🍻 Paye ton Pack !":
                    return ['background-color: #FFD700; color: #000000; font-weight: bold'] * len(row)
                return [''] * len(row)

            styled_df = df_j_display.style.apply(highlight_rows, axis=1)
            st.dataframe(styled_df, use_container_width=True)
        else:
            st.info("Aucun prono enregistré pour ce match.")
