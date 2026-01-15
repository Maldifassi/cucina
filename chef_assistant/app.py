import streamlit as st
from groq import Groq
import json

# --- CONFIGURAZIONE E STILE ---
st.set_page_config(page_title="Chef Assistant AI - Engineering Approach", layout="wide")

# Client Groq (utilizzando la tua chiave API)
client = Groq(api_key=st.secrets["GROQ_API_KEY"])
MODEL_NAME = "llama-3.3-70b-versatile"

# --- INIZIALIZZAZIONE STATO (Chip Huyen: Explicit State Management) ---
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pantry" not in st.session_state:
    # Struttura: {nome_ingrediente: {"quantity": str, "expires_soon": bool}}
    st.session_state.pantry = {}
if "profile" not in st.session_state:
    # Struttura: {"dislikes": [], "health_constraints": []}
    st.session_state.profile = {"dislikes": [], "health_constraints": []}

# --- FUNZIONI DI SUPPORTO ---
def update_internal_state(data):
    """Aggiorna lo stato strutturato della dispensa e del profilo utente."""
    if "ingredients" in data:
        for item in data["ingredients"]:
            name = item["name"].lower().strip()
            # Gestione robusta dei booleani per evitare errori 400
            expires = item.get("expires_soon", False)
            if not isinstance(expires, bool): expires = False
            
            st.session_state.pantry[name] = {
                "quantity": item.get("quantity", "non specificata"),
                "expires_soon": expires
            }
    
    if "dislikes" in data:
        new_dislikes = [d.lower() for d in data["dislikes"]]
        st.session_state.profile["dislikes"] = list(set(st.session_state.profile["dislikes"] + new_dislikes))
        
    if "health_constraints" in data:
        new_constraints = [c.lower() for c in data["health_constraints"]]
        st.session_state.profile["health_constraints"] = list(set(st.session_state.profile["health_constraints"] + new_constraints))

# --- SIDEBAR: TRASPARENZA DELLO STATO ---
def render_sidebar():
    st.sidebar.title("🛠️ Stato dell'Agente")
    st.sidebar.markdown("Visualizzazione in tempo reale delle informazioni estratte.")
    
    st.sidebar.subheader("🛒 Dispensa & Frigo")
    if not st.session_state.pantry:
        st.sidebar.info("Nessun ingrediente rilevato.")
    else:
        for ing, info in st.session_state.pantry.items():
            scadenza = "🔴 **SCADE PRESTO**" if info["expires_soon"] else "🟢"
            st.sidebar.markdown(f"**{ing.capitalize()}**")
            st.sidebar.write(f"- Quantità: {info['quantity']}")
            st.sidebar.write(f"- Stato: {scadenza}")
            st.sidebar.divider()

    st.sidebar.subheader("👤 Profilo Utente")
    if st.session_state.profile["dislikes"]:
        st.sidebar.error(f"**Dispiace:** {', '.join(st.session_state.profile['dislikes'])}")
    if st.session_state.profile["health_constraints"]:
        st.sidebar.warning(f"**Vincoli Salute:** {', '.join(st.session_state.profile['health_constraints'])}")

# --- PROMPT DI SISTEMA (CORE LOGIC) ---
def get_system_prompt():
    return f"""
Sei un Assistente Intelligent per la cucina professionale. Segui le indicazioni di 'AI Engineering' di Chip Huyen.
Il tuo obiettivo è accompagnare l'utente dal caos informativo a una proposta di 3 ricette concrete.

REGOLE DI INTERAZIONE:
1. RACCOLTA DATI: Non fare assunzioni. Se l'utente dice di avere pasta, chiedi quanta e di che tipo. Chiedi sempre se ci sono ingredienti in scadenza.
2. STATO CORRENTE (Usa questi dati per rispondere):
   - Dispensa: {json.dumps(st.session_state.pantry)}
   - Profilo: {json.dumps(st.session_state.profile)}
3. VINCOLI SALUTE/GUSTO: Se l'utente dichiara un vincolo (es. intolleranza al lattosio), memorizzalo e assicurati che le ricette lo rispettino rigorosamente.
4. CRITERI PER PROPORRE RICETTE: Proponi 3 ricette SOLO quando hai almeno 3 ingredienti chiari (con quantità) e hai verificato la presenza di basi (olio, sale, acqua). 
   Se mancano info, continua a porre domande mirate.
5. DETTAGLIO RICETTE: Quando proponi le ricette, sii estremamente minuzioso. Spiega:
   - Nome del piatto e tempo.
   - Ingredienti esatti basati sulla dispensa.
   - Istruzioni passo-passo (fuoco, segnali visivi, tecniche).
   - Dai priorità agli ingredienti contrassegnati come 'expires_soon'.

OUTPUT TOOL: Usa 'extract_info' ogni volta che l'utente fornisce nuove informazioni.
"""

# --- UI PRINCIPALE ---
st.title("👨‍🍳 Kitchen AI Agent")
st.markdown("*Basato sui principi di AI Engineering: Stato Esplicito e Tool Calling.*")

render_sidebar()

# Visualizzazione Chat
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat Input
if prompt := st.chat_input("Ciao! Ho della pasta e del pomodoro..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Definizione del Tool (Function Calling)
    tools = [{
        "type": "function",
        "function": {
            "name": "extract_info",
            "description": "Estrae dati su ingredienti, quantità, scadenze e preferenze.",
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
                            },
                            "required": ["name", "expires_soon"]
                        }
                    },
                    "dislikes": {"type": "array", "items": {"type": "string"}},
                    "health_constraints": {"type": "array", "items": {"type": "string"}}
                }
            }
        }
    }]

    try:
        # Step 1: Estrazione entità
        chat_completion = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "system", "content": get_system_prompt()}] + st.session_state.messages,
            tools=tools,
            tool_choice="auto"
        )

        response_msg = chat_completion.choices[0].message
        
        # Se l'agente decide di usare il tool per aggiornare lo stato
        if response_msg.tool_calls:
            for tool_call in response_msg.tool_calls:
                extracted_data = json.loads(tool_call.function.arguments)
                update_internal_state(extracted_data)
            
            # Step 2: Generazione risposta conversazionale basata sul nuovo stato
            second_completion = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[{"role": "system", "content": get_system_prompt()}] + st.session_state.messages
            )
            final_text = second_completion.choices[0].message.content
        else:
            final_text = response_msg.content

        # Visualizzazione risposta
        with st.chat_message("assistant"):
            st.markdown(final_text)
        
        st.session_state.messages.append({"role": "assistant", "content": final_text})
        st.rerun()

    except Exception as e:
        st.error(f"Errore durante l'elaborazione: {e}")
