import streamlit as st
from groq import Groq
from tavily import TavilyClient
import json
import re

# --- CONFIGURAZIONE PAGINA ---
st.set_page_config(page_title="Chef Agent 70B - Pro", layout="wide")

# Client Inizializzazione (Chiavi dai secrets)
client = Groq(api_key=st.secrets["GROQ_API_KEY"])
tavily = TavilyClient(api_key=st.secrets["TAVILY_API_KEY"])

# MODELLO DI PUNTA (Preciso e potente per tool-calling)
MODEL_NAME = "llama-3.3-70b-versatile"

# --- STATO ESPLICITO (Capitolo 6 Chip Huyen) ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pantry" not in st.session_state:
    st.session_state.pantry = {}
if "profile" not in st.session_state:
    st.session_state.profile = {
        "num_people": None, 
        "health_constraints": [], 
        "checked": False
    }

def sync_data(data):
    """Aggiorna lo stato strutturato della cucina."""
    if not data: return False
    
    if data.get("num_people"):
        st.session_state.profile["num_people"] = data["num_people"]
    
    if "health_constraints" in data:
        constraints = data["health_constraints"]
        if isinstance(constraints, list) and len(constraints) > 0:
            st.session_state.profile["health_constraints"] = list(set(st.session_state.profile["health_constraints"] + constraints))
        st.session_state.profile["checked"] = True

    if data.get("ingredients"):
        for item in data["ingredients"]:
            name = str(item["name"]).lower().strip()
            st.session_state.pantry[name] = {
                "quantity": str(item.get("quantity", "non specificata")),
                "expires_soon": bool(item.get("expires_soon", False))
            }
    return True

# --- SIDEBAR: TRASPARENZA DELLO STATO ---
def render_sidebar():
    st.sidebar.title("🇮🇹 Stato dell'Agente")
    p = st.session_state.profile
    st.sidebar.subheader("📌 Requisiti Minimi")
    st.sidebar.markdown(f"👥 Persone: **{p['num_people'] if p['num_people'] else 'Mancante ❌'}**")
    st.sidebar.markdown(f"🏥 Dieta: **{'Verificata ✅' if p['checked'] else 'Da chiedere ❌'}**")
    if p["health_constraints"]:
        st.sidebar.caption(f"Vincoli: {', '.join(p['health_constraints'])}")
    
    st.sidebar.divider()
    st.sidebar.subheader("🛒 Dispensa Strutturata")
    if not st.session_state.pantry:
        st.sidebar.write("In attesa di ingredienti...")
    else:
        for ing, info in st.session_state.pantry.items():
            scad = "🔴" if info["expires_soon"] else "🟢"
            st.sidebar.write(f"{scad} **{ing.capitalize()}**")
            st.sidebar.caption(f"Q.tà: {info['quantity']}")

# --- PROMPT DINAMICO (Previene la perdita di memoria) ---
def get_current_context_prompt():
    p = st.session_state.profile
    dispensa = ", ".join([f"{k} ({v['quantity']})" for k, v in st.session_state.pantry.items()])
    return f"""Sei un Executive Chef Italiano Professionale. 
DATA ODIERNA: 15 Gennaio 2026.

STATO ATTUALE (Non chiedere dati già presenti qui):
- Persone: {p['num_people'] if p['num_people'] else 'Sconosciuto'}
- Intolleranze: {', '.join(p['health_constraints']) if p['health_constraints'] else 'Nessuna dichiarata'}
- Ingredienti in lista: [{dispensa if dispensa else 'Vuota'}]

REGOLE RIGIDE:
1. Se ricevi nuovi dati (ingredienti, persone, allergie), DEVI usare il tool 'sync_kitchen'.
2. Non proporre ricette finché non sai Persone e Intolleranze.
3. Se hai tutto, proponi 3 ricette italiane REALI scalate per il numero di persone.
4. NON mostrare JSON o tag tecnici. Sii cordiale e dettagliato.
"""

# --- UI PRINCIPALE ---
st.title("👨‍🍳 Chef Agent 70B Intelligence")
render_sidebar()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]): st.markdown(msg["content"])

if prompt := st.chat_input("Inserisci ingredienti, persone o diete..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"): st.markdown(prompt)

    tools = [{
        "type": "function",
        "function": {
            "name": "sync_kitchen",
            "description": "Sincronizza i dati strutturati della cucina",
            "parameters": {
                "type": "object",
                "properties": {
                    "num_people": {"type": "integer"},
                    "health_constraints": {"type": "array", "items": {"type": "string"}},
                    "ingredients": {
                        "type": "array", 
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "quantity": {"type": "string"},
                                "expires_soon": {"type": "boolean"}
                            },
                            "required": ["name"]
                        }
                    }
                }
            }
        }
    }]

    try:
        # STEP 1: Analisi e Sync
        res = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "system", "content": get_current_context_prompt()}] + st.session_state.messages,
            tools=tools,
            tool_choice="auto"
        )

        resp_msg = res.choices[0].message
        if resp_msg.tool_calls:
            for tc in resp_msg.tool_calls:
                sync_data(json.loads(tc.function.arguments))
        elif "{" in (resp_msg.content or ""):
            match = re.search(r'(\{.*\})', resp_msg.content, re.DOTALL)
            if match: sync_data(json.loads(match.group(1)))

        # STEP 2: Controllo Requisiti e Ricerca Web
        p = st.session_state.profile
        ready = p["num_people"] and p["checked"] and len(st.session_state.pantry) >= 3
        
        context = ""
        if ready:
            diet = ", ".join(p["health_constraints"])
            q = f"ricetta italiana autentica per {p['num_people']} persone con {', '.join(st.session_state.pantry.keys())} dieta {diet}"
            search_res = tavily.search(query=q, search_depth="advanced", include_domains=["giallozafferano.it", "cucchiaio.it"], max_results=2)
            context = "Risultati web reali: " + "\n".join([r['content'] for r in search_res['results']])

        # STEP 3: Risposta Finale (Conversazionale)
        final_res = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": get_current_context_prompt()},
                {"role": "user", "content": prompt},
                {"role": "system", "content": f"CONTESTO WEB: {context}. Rispondi solo come testo pulito."}
            ]
        )
        
        ans = re.sub(r'<.*?>', '', final_res.choices[0].message.content)
        with st.chat_message("assistant"): st.markdown(ans)
        st.session_state.messages.append({"role": "assistant", "content": ans})
        st.rerun()

    except Exception as e:
        st.error(f"Errore tecnico: {e}")
