import streamlit as st
import pandas as pd
from datetime import timedelta, datetime
import re
import io
import json
import os
import urllib.parse

# --- CONFIGURACIÓN ESTÉTICA NANO BANANA ---
st.set_page_config(page_title="Espaceite Logistics ERP", layout="wide")

st.markdown("""
    <style>
    .stApp { background-color: #F8FAF8; }
    h1, h2, h3 { color: #1B5E20; font-family: 'Segoe UI'; }
    .stButton>button { background-color: #2E7D32; color: white; border-radius: 12px; border: none; transition: 0.3s; }
    .stButton>button:hover { background-color: #FBC02D; color: #1B5E20; transform: scale(1.02); }
    [data-testid="stHeader"] { background: rgba(0,0,0,0); }
    .stMetric { background-color: #FFFFFF; padding: 10px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.05); }
    </style>
""", unsafe_allow_html=True)

# --- RUTAS DE ARCHIVOS ---
DB_MAESTROS = "config_espaceite.json"
DB_HISTORIAL = "historial_espaceite.json"
LOGO_PATH = "logo.jpeg"

# --- SEGURIDAD ---
USUARIOS = {
    "admin": {"pass": "admin123", "rol": "ADMINISTRADOR"},
    "lorena": {"pass": "user123", "rol": "USUARIO_OPERATIVO"}
}

if 'logueado' not in st.session_state: st.session_state.logueado = False
if 'cajas_temp' not in st.session_state: st.session_state.cajas_temp = 0
if 'exp_temp' not in st.session_state: st.session_state.exp_temp = ""

# --- LOGIN ---
if not st.session_state.logueado:
    col1, col2, col3 = st.columns([1,2,1])
    with col2:
        if os.path.exists(LOGO_PATH): st.image(LOGO_PATH, width=200)
        st.title("🔒 Acceso Espaceite")
        u = st.text_input("Usuario").lower()
        p = st.text_input("Contraseña", type="password")
        if st.button("Ingresar", use_container_width=True):
            if u in USUARIOS and USUARIOS[u]["pass"] == p:
                st.session_state.logueado, st.session_state.usuario, st.session_state.rol = True, u, USUARIOS[u]["rol"]
                st.rerun()
            else: st.error("❌ Credenciales incorrectas")
    st.stop()

# --- CARGA Y GUARDADO DE DATOS ---
def cargar_json(ruta, default):
    if os.path.exists(ruta):
        with open(ruta, "r") as f: return json.load(f)
    return default

def guardar_json(ruta, datos):
    with open(ruta, "w") as f: json.dump(datos, f)

if 'db' not in st.session_state: st.session_state.db = cargar_json(DB_MAESTROS, {"agentes": [], "lineas": [], "exportadores": []})
if 'historial' not in st.session_state: st.session_state.historial = cargar_json(DB_HISTORIAL, [])

# --- HEADER APP ---
c_logo, c_titulo, c_user = st.columns([1, 6, 2])
with c_logo:
    if os.path.exists(LOGO_PATH): st.image(LOGO_PATH, use_container_width=True)
with c_titulo: st.title("🟢 Espaceite Logistics ERP")
with c_user:
    st.write(f"👤 **{st.session_state.usuario.upper()}**")
    if st.button("Cerrar Sesión"): 
        st.session_state.logueado = False
        st.rerun()

tabs = st.tabs(["🤖 Ingreso Inteligente", "📋 Itinerario & Correo", "📊 Historial/KPIs", "⚙️ Mantenimiento"])

# --- PESTAÑA 1: INGRESO INTELIGENTE (WhatsApp / Excel) ---
with tabs[0]:
    st.header("1. Captura de Pedido")
    modo = st.radio("Selecciona origen:", ["Mensaje de WhatsApp", "Archivo Excel"])
    
    txt_input = ""
    if modo == "Mensaje de WhatsApp":
        txt_input = st.text_area("Pega el texto aquí:", placeholder="Ej: K-FOODS solicita 20 CAJAS...", height=150)
    else:
        file = st.file_uploader("Sube el Excel", type=["xlsx", "xls"])
        if file:
            df_file = pd.read_excel(file)
            txt_input = df_file.to_string().upper()
            st.write("Vista previa del archivo:")
            st.dataframe(df_h_preview := df_file.head(3))

    if st.button("🔍 Procesar Información"):
        if txt_input:
            # Lógica de detección de cajas
            cajas = 0
            match_carga = re.search(r'(\d+)\s+CARGA', txt_input.upper())
            if match_carga: 
                cajas = int(match_carga.group(1)) * 500
            else:
                cajas = sum([int(x) for x in re.findall(r'(\d+)\s+CAJA', txt_input.upper())])
            
            # Lógica de detección de exportador
            exp_det = ""
            for e in st.session_state.db["exportadores"]:
                if e["nombre"].upper() in txt_input.upper():
                    exp_det = e["nombre"]
                    break
            
            st.session_state.cajas_temp = cajas
            st.session_state.exp_temp = exp_det
            
            if cajas > 0:
                st.success(f"✅ Se detectaron **{cajas} CAJAS** para el exportador **{exp_det if exp_det else 'NO DETECTADO'}**.")
                st.info("Pasa a la pestaña 'Itinerario & Correo' para finalizar.")
            else:
                st.warning("⚠️ No se detectaron cantidades. Por favor, ingresa los datos manualmente en la siguiente pestaña.")

# --- PESTAÑA 2: GENERAR ITINERARIO & CORREO ---
with tabs[1]:
    st.header("2. Configuración de Itinerario")
    
    col_a, col_b = st.columns(2)
    f_vuelo = col_a.date_input("Fecha estimada de vuelo (ETD)")
    f_ingreso = col_b.date_input("Fecha de ingreso (Cut Off)", value=f_vuelo - timedelta(days=1))
    
    # Restricción de días
    vuelo_valido = f_vuelo.weekday() not in [4, 5] # 4=Viernes, 5=Sábado
    if not vuelo_valido: st.error("❌ No se permiten vuelos los días Viernes o Sábados.")

    # Selección de exportador (auto-completado)
    lista_exp = [e["nombre"] for e in st.session_state.db["exportadores"]]
    try:
        idx_default = lista_exp.index(st.session_state.exp_temp)
    except:
        idx_default = 0
    
    exp_sel = st.selectbox("Seleccione Exportador", lista_exp if lista_exp else ["VACIÓ - VE A MANTENIMIENTO"], index=idx_default)
    
    col_c, col_d, col_e = st.columns(3)
    ag_sel = col_c.selectbox("Agente de Carga", st.session_state.db["agentes"])
    ln_sel = col_d.selectbox("Aerolínea", st.session_state.db["lineas"])
    cajas_final = col_e.number_input("N° de Cajas Final", value=st.session_state.cajas_temp)
    
    phlas = cajas_final / 100
    st.metric("Total Parihuelas (PHLAS)", phlas)

    if st.button("🚀 Generar Itinerario y Link de Correo") and vuelo_valido:
        # 1. Crear Excel en memoria
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df_it = pd.DataFrame([{
                "EXPORTADOR": exp_sel, "ETD": f_vuelo.strftime('%d/%m/%Y'),
                "INGRESO": f_ingreso.strftime('%d/%m/%Y'), "CAJAS": cajas_final,
                "PHLAS": phlas, "AGENTE": ag_sel, "AEROLINEA": ln_sel
            }])
            df_it.to_excel(writer, index=False, sheet_name='ITINERARIO')
        
        # 2. Guardar en Historial
        nuevo_reg = {
            "ID": datetime.now().strftime("%d%m%H%M"), "Fecha": datetime.now().strftime("%d/%m/%Y"),
            "Semana": f_vuelo.isocalendar()[1], "Exportador": exp_sel, "Cajas": cajas_final,
            "PHLAS": phlas, "Estado": "PENDIENTE"
        }
        st.session_state.historial.append(nuevo_reg)
        guardar_json(DB_HISTORIAL, st.session_state.historial)
        
        st.success("✅ Itinerario generado con éxito.")
        st.download_button("📥 Descargar Excel", output.getvalue(), f"ITINERARIO_{exp_sel}.xlsx")
        
        # 3. Link de Correo
        correo_destino = next((e["correo"] for e in st.session_state.db["exportadores"] if e["nombre"] == exp_sel), "")
        asunto = f"ITINERARIO DE DESPACHO - {exp_sel} - SEMANA {f_vuelo.isocalendar()[1]}"
        cuerpo = f"Estimados,\n\nSe adjunta el itinerario para el despacho de {cajas_final} cajas ({phlas} PHLAS).\nETD: {f_vuelo.strftime('%d/%m/%Y')}\n\nSaludos."
        mailto_link = f"mailto:{correo_destino}?subject={urllib.parse.quote(asunto)}&body={urllib.parse.quote(cuerpo)}"
        st.markdown(f"### [✉️ CLIC AQUÍ PARA ENVIAR CORREO A {exp_sel.upper()}]({mailto_link})")

# --- PESTAÑA 3: HISTORIAL Y KPIs ---
with tabs[2]:
    st.header("📊 Control de Gestión")
    if st.session_state.historial:
        df_hist = pd.DataFrame(st.session_state.historial)
        
        # Editor de estados
        st.subheader("Histórico de Despachos")
        df_editado = st.data_editor(
            df_hist, 
            column_config={"Estado": st.column_config.SelectboxColumn("Estado", options=["CUMPLIÓ", "PENDIENTE", "NO CUMPLIÓ"])},
            use_container_width=True
        )
        if st.button("💾 Actualizar Estados"):
            st.session_state.historial = df_editado.to_dict(orient="records")
            guardar_json(DB_HISTORIAL, st.session_state.historial)
            st.rerun()

        st.divider()
        st.subheader("📈 KPI: Gestión de Cajas por Exportador")
        kpi_data = df_editado.groupby("Exportador")["Cajas"].sum().reset_index()
        st.bar_chart(kpi_data, x="Exportador", y="Cajas", color="#FBC02D")
    else:
        st.info("No hay datos en el historial.")

# --- PESTAÑA 4: MANTENIMIENTO ---
with tabs[3]:
    st.header("⚙️ Mantenimiento de Maestros")
    
    c1, c2, c3 = st.columns(3)
    
    with c1:
        with st.form("add_exp", clear_on_submit=True):
            st.write("➕ **Exportador**")
            n = st.text_input("Nombre")
            m = st.text_input("Correo")
            if st.form_submit_button("Guardar"):
                if n:
                    st.session_state.db["exportadores"].append({"nombre": n.upper(), "correo": m})
                    guardar_json(DB_MAESTROS, st.session_state.db); st.rerun()
    
    with c2:
        with st.form("add_ag", clear_on_submit=True):
            st.write("➕ **Agente**")
            n = st.text_input("Nombre")
            if st.form_submit_button("Guardar"):
                if n:
                    st.session_state.db["agentes"].append(n.upper())
                    guardar_json(DB_MAESTROS, st.session_state.db); st.rerun()

    with c3:
        with st.form("add_ln", clear_on_submit=True):
            st.write("➕ **Aerolínea**")
            n = st.text_input("Nombre")
            if st.form_submit_button("Guardar"):
                if n:
                    st.session_state.db["lineas"].append(n.upper())
                    guardar_json(DB_MAESTROS, st.session_state.db); st.rerun()

    # ELIMINAR REGISTROS (ADMIN)
    if st.session_state.rol == "ADMINISTRADOR":
        st.divider()
        st.subheader("🗑️ Eliminar Registros")
        col_del1, col_del2 = st.columns(2)
        
        # Eliminar Exportador
        exp_list = [e["nombre"] for e in st.session_state.db["exportadores"]]
        exp_to_del = col_del1.selectbox("Exportador a eliminar", ["Seleccione..."] + exp_list)
        if col_del1.button("❌ Eliminar Exportador") and exp_to_del != "Seleccione...":
            st.session_state.db["exportadores"] = [e for e in st.session_state.db["exportadores"] if e["nombre"] != exp_to_del]
            guardar_json(DB_MAESTROS, st.session_state.db); st.rerun()