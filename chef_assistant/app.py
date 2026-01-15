import streamlit as st
from groq import Groq
from tavily import TavilyClient
if "pantry" not in st.session_state:
    st.session_state.pantry = {}
import json

# --- CONFIGURAZIONE ---
st.set_page_config(page_title="Chef Pro AI - Tavily Search", layout="wide")
client = Groq(api_key=st.secrets["GROQ_API_KEY"])
tavily = TavilyClient(api_key=st.secrets["TAVILY_API_KEY"])
MODEL_NAME = "llama-3.3-70b-versatile"

# --- STATO (AI Engineering Principles) ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pantry" not in st.session_state:
    st.session_state.pantry = {}
if "profile" not in st.session_state:
    st.session_state.profile = {"dislikes": [], "health_constraints": []}

# --- FUNZIONI CORE ---
def search_italian_recipes(items):
    """Esegue una ricerca agentica su Tavily per ricette autentiche."""
    query = f"ricette tradizionali cucina italiana autentica con {', '.join(items)}"
    try:
        results = tavily.search(
            query=query,
            search_depth="advanced",
            include_domains=["giallozafferano.it", "cucchiaio.it", "lacucinaitaliana.it"],
            max_results=3
        )
        return results['results']
    except Exception:
        return []

def update_state(data):
    """Aggiorna la sidebar e la memoria strutturata dell'agente."""
    if "ingredients" in data:
        for item in data["ingredients"]:
            st.session_state.pantry[item["name"].lower()] = {
                "quantity": item.get("quantity", "non specificata"),
                "expires_soon": item.get("expires_soon", False)
            }
    if "dislikes" in data:
        st.session_state.profile["dislikes"] = list(set(st.session_state.profile["dislikes"] + data["dislikes"]))
    if "health_constraints" in data:
        st.session_state.profile["health_constraints"] = list(set(st.session_state.profile["health_constraints"] + data["health_constraints"]))

# --- UI SIDEBAR ---
def render_sidebar():
    st.sidebar.title("🇮🇹 Dispensa Digitale")
    with st.sidebar.expander("🛒 Ingredienti", expanded=True):
        if not st.session_state.pantry: st.write("Vuota")
        for ing, info in st.session_state.pantry.items():
            scad = "🔴" if info["expires_soon"] else "🟢"
            st.sidebar.markdown(f"{scad} **{ing.capitalize()}**")
            st.sidebar.caption(f"Quantità: {info['quantity']}")
    
    with st.sidebar.expander("👤 Vincoli & Salute", expanded=True):
        st.sidebar.write(f"**No:** {', '.join(st.session_state.profile['dislikes']) or 'Nessuna'}")
        st.sidebar.write(f"**Salute:** {', '.join(st.session_state.profile['health_constraints']) or 'Nessuna'}")

# --- PROMPT DI SISTEMA ---
SYSTEM_PROMPT = f"""
Sei un Executive Chef esperto in cucina italiana. Segui un approccio di AI Engineering:
1. RACCOLTA: Usa 'extract_info' per mappare ingredienti, quantità e vincoli. 
2. INTERAZIONE: Sii conversazionale. Chiedi chiarimenti su quantità e scadenze se mancano.
3. RICERCA: Non inventare ricette se non sei sicuro della tradizione. Usa i dati di Tavily per garantire l'autenticità italiana.
4. RIGORE: Usa solo ciò che l'utente ha. Dai priorità assoluta agli ingredienti in scadenza (🔴).
5. DETTAGLIO: Fornisci ricette passo-passo ultra-dettagliate (tempi, segnali visivi, tecniche).

STATO ATTUALE:
Dispensa: {json.dumps(st.session_state.pantry)}
Profilo: {json.dumps(st.session_state.profile)}
"""

# --- INTERFACCIA CHAT ---
st.title("👨‍🍳 Chef Assistente (Tavily AI)")
render_sidebar()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Ciao Chef! In frigo ho..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Definizione Tool
    tools = [{
        "type": "function",
        "function": {
            "name": "extract_info",
            "description": "Aggiorna la dispensa e i vincoli utente",
            "parameters": {
                "type": "object",
                "properties": {
                    "ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "quantity": {"type": "string"},
                                "expires_soon": {"type": "boolean"}
                            }
                        }
                    },
                    "dislikes": {"type": "array", "items": {"type": "string"}},
                    "health_constraints": {"type": "array", "items": {"type": "string"}}
                }
            }
        }
    }]

    # Step 1: Estrazione e Analisi
    res = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.messages,
        tools=tools
    )

    if res.choices[0].message.tool_calls:
        for tool_call in res.choices[0].message.tool_calls:
            update_state(json.loads(tool_call.function.arguments))
        
        # Step 2: Decisione Agente (Cerca se ha abbastanza ingredienti)
        if len(st.session_state.pantry) >= 3:
            search_context = search_italian_recipes(list(st.session_state.pantry.keys()))
            context_text = "\n".join([f"Ricetta: {r['content']}" for r in search_context])
            
            # Step 3: Generazione Finale
            final_res = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                    {"role": "system", "content": f"Usa queste fonti reali per le 3 ricette: {context_text}"}
                ]
            )
            msg_text = final_res.choices[0].message.content
        else:
            msg_text = "Ho aggiunto tutto alla dispensa! Ma per farti una proposta di cucina italiana degna di nota, avrei bisogno di sapere se hai altri ingredienti o condimenti (olio, spezie, basi)."
    else:
        msg_text = res.choices[0].message.content

    with st.chat_message("assistant"):
        st.markdown(msg_text)
    st.session_state.messages.append({"role": "assistant", "content": msg_text})
    st.rerun()
