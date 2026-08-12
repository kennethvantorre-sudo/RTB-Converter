import streamlit as st
import pandas as pd
import PyPDF2
import re
from io import BytesIO
import base64

# 🎨 1. PAGINA INSTELLINGEN
st.set_page_config(page_title="Certus - PDF Import Tool", page_icon="🚂", layout="wide")

# --- ✨ MAGISCHE START ANIMATIE ✨ ---
def speel_certus_animatie():
    if 'animatie_gespeeld' not in st.session_state:
        try:
            with open("logo.png", "rb") as f:
                data = f.read()
                b64_logo = base64.b64encode(data).decode("utf-8")
                
            css_animatie = f"""
            <style>
            #splash-screen {{
                position: fixed;
                top: 0;
                left: 0;
                width: 100vw;
                height: 100vh;
                background-color: #0e1117;
                z-index: 99999;
                display: flex;
                justify-content: center;
                align-items: center;
                animation: fadeOut 1.5s forwards;
                animation-delay: 2s;
                pointer-events: none;
            }}
            #splash-logo {{
                width: 350px;
                animation: moveAndShrink 1.5s forwards;
                animation-delay: 1.5s;
            }}
            
            @keyframes fadeOut {{
                0% {{ opacity: 1; }}
                100% {{ opacity: 0; visibility: hidden; }}
            }}
            
            @keyframes moveAndShrink {{
                0% {{ transform: scale(1) translate(0, 0); opacity: 1; }}
                100% {{ transform: scale(0.3) translate(-100vw, -100vh); opacity: 0; }}
            }}
            </style>
            <div id="splash-screen">
                <img id="splash-logo" src="data:image/png;base64,{b64_logo}">
            </div>
            """
            st.markdown(css_animatie, unsafe_allow_html=True)
            st.session_state.animatie_gespeeld = True
        except Exception as e:
            st.warning("⚠️ Animatie tip: Ik kan 'logo.png' niet vinden.")

speel_certus_animatie()
# ------------------------------------

# 🎨 2. ZIJBALK (SIDEBAR)
with st.sidebar:
    try:
        st.image("logo.png", width=180)
    except:
        st.write("🚂 **Certus Rail Solutions**")
    
    st.markdown("---")
    st.header("📌 Hoe werkt het?")
    st.write("1. **Kies** de juiste bron in het hoofdmenu.")
    st.write("2. **Upload** het gevraagde bestand.")
    st.write("3. **Controleer** de tabel.")
    st.write("4. **Download** de Excel voor RailCube.")
    st.markdown("---")
    st.caption("Operationele Tool v5.2 - Nieuwe Wagons (Excel), Burando & Strabag Support")

# --- DE HERMES HEADERS (Centraal voor alle motoren) ---
headers = [
    "Type\nType\nType", "Volgorde van de wagens\nOrdre de wagons\nWagons Order",
    "Goedkeuring materiaal\nApprobation matériel\nApprouval material",
    "Kenteken wagon (12cijfers)\nImmatriculation de wagon (12 chiffres)\nvehicale registration number (12 figures)",
    "Netto Gewicht\nPoids nette\nNet Weight", "Tarra Gewicht\nPoids Tare\nTare Weight",
    "Bruto Gewicht\nPoids Brut\nGross weight", "Lengte\nLongueur\nLength",
    "Assen\nEssieux\nAxes", "Positie handrem\nPosition du frein\nPosition handbrake",
    "Gewicht handrem\nPoids frein à main\nWeight handbrake",
    "Soort rem (manueel-autom)\nType de frein (manuel-automatique)\nType brake (manuel-autom)",
    "Geremd gewicht ledig (ton)\nPoids frein à vide (tonnes)\nBraked weight empty (ton)",
    "Omstelgewicht\nPoids pivot\nWeight divider", "Geremd gewicht beladen (ton)\nPoids frein à chargé (tonnes)\nBraked weight loaded (ton)",
    "Revisiedatum op wagon\nDate de révision du wagon\nRevision date", "Snelheid\nVitesse\nSpeed", "C4\nC4\nC4", "D4\nD4\nD4",
    "UN Nummer"
]

# --- MOTOR 1: RTB CONVERTER ---
def rtb_pdf_naar_railcube(pdf_file):
    wagons = []
    try:
        pdf_file.seek(0)
        reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
        
        lines = text.split('\n')
        for line in lines:
            match = re.search(r'^\s*(\d+?)\s*(\d{2})\s*(\d{2})\s*(\d{4})\s*(\d{3}-\d)\s+([A-Za-z]+)\s+(.*)', line)
            if match:
                pos = int(match.group(1))
                w_nr = match.group(2) + match.group(3) + match.group(4) + match.group(5).replace('-', '')
                w_type = match.group(6)
                rest_van_regel = match.group(7)

                un_match = re.search(r'UN\s*(\d{4})', line)
                un_nr = un_match.group(1) if un_match else ""

                nums = re.findall(r'\d+', rest_van_regel)
                idx_lengte = -1
                for i, n in enumerate(nums):
                    if float(n) >= 100:
                        idx_lengte = i
                        break
                        
                if idx_lengte != -1 and len(nums) >= idx_lengte + 4:
                    lengte_dm = float(nums[idx_lengte])
                    tara_val = float(nums[idx_lengte+1])
                    val2 = float(nums[idx_lengte+2])
                    val3 = float(nums[idx_lengte+3])
                    
                    if abs((tara_val + val2) - val3) <= 10:
                        tarra_kg = tara_val
                        lading_kg = val2
                        bruto_kg = val3
                        rem_p_kg = float(nums[idx_lengte+4]) if len(nums) > idx_lengte + 4 else 0.0
                    else:
                        tarra_kg = tara_val
                        bruto_kg = val2
                        lading_kg = bruto_kg - tarra_kg 
                        rem_p_kg = val3
                    
                    assen_str = str(nums[idx_lengte-1]) if idx_lengte > 0 else "4"
                    assen = int(assen_str[-1]) 
                    
                    wagons.append({
                        'Type': w_type, 'Volgorde': pos, 'Kenteken': w_nr,
                        'Netto': lading_kg / 1000.0, 'Tarra': tarra_kg / 1000.0, 'Bruto': bruto_kg / 1000.0,
                        'Lengte': lengte_dm / 10.0, 'Assen': assen, 'RemP': rem_p_kg / 1000.0, 'UN': un_nr
                    })
    except Exception as e:
        st.error(f"Fout bij verwerking RTB: {e}")
        return pd.DataFrame()

    if not wagons:
        return pd.DataFrame()
    
    df_result = pd.DataFrame(columns=headers)
    for w in wagons:
        row = {
            headers[0]: w['Type'], headers[1]: w['Volgorde'], headers[3]: w['Kenteken'],
            headers[4]: w['Netto'], headers[5]: w['Tarra'], headers[6]: w['Bruto'],
            headers[7]: w['Lengte'], headers[8]: w['Assen'], headers[14]: w['RemP'], headers[19]: w['UN']
        }
        df_result = pd.concat([df_result, pd.DataFrame([row])], ignore_index=True)
    
    df_result = df_result.fillna("")
    return df_result

# --- MOTOR 2: NIEUWE WAGONS CONVERTER (EXCEL VERSIE) ---
def nieuwe_wagons_excel_naar_railcube(excel_file):
    try:
        excel_file.seek(0)
        xl = pd.ExcelFile(excel_file, engine='openpyxl')
        # We pakken gewoon het eerste tabblad
        df_raw = xl.parse(sheet_name=xl.sheet_names[0], header=None)
        
        wagons = []
        for idx, row in df_raw.iterrows():
            val_col_0 = str(row[0]).strip() if pd.notna(row[0]) else ""
            # We zoeken naar de regels die starten met een volgnummer (kolom A)
            if val_col_0.isdigit() and pd.notna(row[1]):
                try:
                    volgorde = int(val_col_0)
                    wagon_raw = str(row[1]).strip()
                    # We maken het wagonnummer proper door enkel de cijfers te houden
                    wagon_clean = "".join(filter(str.isdigit, wagon_raw))
                    
                    if len(wagon_clean) < 11:
                        continue
                        
                    # Gegevens ophalen uit de specifieke kolommen van het Excel bestand
                    lengte_dm = float(str(row[2]).replace(',', '.').strip()) if pd.notna(row[2]) else 199.0
                    netto_q = float(str(row[3]).replace(',', '.').strip()) if pd.notna(row[3]) else 0.0
                    massa_tot_q = float(str(row[4]).replace(',', '.').strip()) if pd.notna(row[4]) else 210.0
                    frein_t = float(str(row[5]).replace(',', '.').strip()) if pd.notna(row[5]) else 21.0
                    handrem_t = float(str(row[7]).replace(',', '.').strip()) if pd.notna(row[7]) else 23.0
                    
                    # Omrekenen van quintals (q) naar tonnen (delen door 10)
                    netto_ton = netto_q / 10.0
                    bruto_ton = massa_tot_q / 10.0
                    tarra_ton = bruto_ton - netto_ton
                    
                    # Zekerheidscheck: tarra mag nooit 0 of negatief zijn
                    if tarra_ton <= 0:
                        tarra_ton = bruto_ton
                        
                    # Omrekenen van decimeter naar meter
                    lengte_m = lengte_dm / 10.0
                    
                    wagons.append({
                        "Volgorde": volgorde,
                        "Kenteken": wagon_clean,
                        "Netto": netto_ton,
                        "Tarra": tarra_ton,
                        "Bruto": bruto_ton,
                        "Lengte": lengte_m,
                        "Assen": 4, 
                        "RemP": frein_t,
                        "RemHand": handrem_t,
                        "Type": "Wagon"
                    })
                except Exception as row_e:
                    continue
                    
        if not wagons:
            return pd.DataFrame()
            
        df_result = pd.DataFrame(columns=headers)
        for w in wagons:
            row_dict = {
                headers[0]: w['Type'],
                headers[1]: w['Volgorde'],
                headers[3]: w['Kenteken'],
                headers[4]: w['Netto'],
                headers[5]: w['Tarra'],
                headers[6]: w['Bruto'],
                headers[7]: w['Lengte'],
                headers[8]: w['Assen'],
                headers[12]: w['RemP'],
                headers[10]: w['RemHand']
            }
            df_result = pd.concat([df_result, pd.DataFrame([row_dict])], ignore_index=True)
            
        return df_result
    except Exception as e:
        st.error(f"Fout bij verwerking Nieuwe Wagons Excel: {e}")
        return pd.DataFrame()


# --- MOTOR 3: DOUGLAS CONVERTER ---
def douglas_pdf_naar_railcube(pdf_file, un_code):
    wagons = []
    try:
        pdf_file.seek(0)
        reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
            
        volgorde = 1
        for line in text.split('\n'):
            match = re.search(r'(\d{2}\s*\d{2}\s*\d{4}\s*\d{3}-\d)\s+([A-Za-z])\s+([\d.,]+)\s+([\d.,]+)\s+([\d.,]+)', line)
            if match:
                wagon_raw = match.group(1)
                loaded_kg_raw = match.group(4)
                wagon_clean = re.sub(r'[\s-]', '', wagon_raw) 
                loaded_tonnes = float(loaded_kg_raw.replace('.', '')) / 1000.0
                
                wagons.append({
                    "Volgorde": volgorde,
                    "Kenteken": wagon_clean,
                    "Netto": loaded_tonnes,
                    "UN": un_code 
                })
                volgorde += 1
    except Exception as e:
        st.error(f"Fout bij verwerking Douglas: {e}")
        return pd.DataFrame()

    if not wagons:
        return pd.DataFrame()
    
    df_result = pd.DataFrame(columns=headers)
    for w in wagons:
        row = {
            headers[1]: w['Volgorde'], 
            headers[3]: w['Kenteken'],
            headers[4]: w['Netto'], 
            headers[19]: w['UN']
        }
        df_result = pd.concat([df_result, pd.DataFrame([row])], ignore_index=True)
    
    df_result = df_result.fillna("")
    return df_result

# --- MOTOR 4: LINEAS CONVERTER ---
def lineas_pdf_naar_railcube(pdf_file):
    wagons = []
    try:
        pdf_file.seek(0)
        reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
            
        wagon_pattern = re.compile(r'\d{4}\s\d{4}\s\d{3}-\d')
        volgorde = 1
        for line in text.split('\n'):
            wagon_match = wagon_pattern.search(line)
            if wagon_match:
                wagon_nr = wagon_match.group(0).replace(" ", "").replace("-", "")
                un_nr = "1202" if "1202" in line else ""
                lading = 0.0
                
                if "28" in line:
                    remgewicht = 28
                else:
                    rem_match = re.findall(r'\b\d{2}\b', line)
                    clean_rem = [r for r in rem_match if r not in ["12", "30", str(volgorde)]]
                    remgewicht = int(clean_rem[0]) if clean_rem else 0

                wagons.append({
                    "Volgorde": volgorde,
                    "Kenteken": wagon_nr,
                    "Netto": lading,
                    "RemP": remgewicht,
                    "UN": un_nr,
                    "Type": "Ketelwagen"
                })
                volgorde += 1
    except Exception as e:
        st.error(f"Fout bij verwerking Lineas: {e}")
        return pd.DataFrame()

    if not wagons:
        return pd.DataFrame()

    df_result = pd.DataFrame(columns=headers)
    for w in wagons:
        row = {
            headers[0]: w['Type'],
            headers[1]: w['Volgorde'],
            headers[3]: w['Kenteken'],
            headers[4]: w['Netto'],
            headers[14]: w['RemP'],
            headers[19]: w['UN']
        }
        df_result = pd.concat([df_result, pd.DataFrame([row])], ignore_index=True)
        
    df_result = df_result.fillna("")
    return df_result

# --- MOTOR 5: STRABAG EXCEL CONVERTER ---
def strabag_excel_naar_railcube(excel_file):
    try:
        excel_file.seek(0)
        xl = pd.ExcelFile(excel_file, engine='openpyxl')
        target_sheet = None
        for sheet in xl.sheet_names:
            if "WAGENLISTE" in sheet.upper():
                target_sheet = sheet
                break
        
        if not target_sheet:
            st.error("❌ Kon het tabblad 'Wagenliste' niet vinden in de Excel!")
            return pd.DataFrame()
            
        df_raw = xl.parse(sheet_name=target_sheet, header=None)
        wagons = []
        for idx, row in df_raw.iterrows():
            val_col_0 = str(row[0]).strip() if pd.notna(row[0]) else ""
            if val_col_0.isdigit() and pd.notna(row[1]):
                try:
                    d1 = str(row[1]).split('.')[0].strip().zfill(2)
                    d2 = str(row[2]).split('.')[0].strip().zfill(2)
                    d3 = str(row[3]).split('.')[0].strip().zfill(4)
                    d4 = str(row[4]).split('.')[0].strip().zfill(3)
                    d5 = str(row[5]).split('.')[0].strip()
                    wagon_nr = f"{d1}{d2}{d3}{d4}{d5}"
                    
                    if len(wagon_nr) < 11:
                        continue
                        
                    wagon_type = str(row[6]).strip() if pd.notna(row[6]) else "Kgs"
                    assen = int(str(row[7]).split('.')[0]) if pd.notna(row[7]) and str(row[7]).split('.')[0].isdigit() else 4
                    
                    lengte = float(str(row[9]).replace(',', '.').strip()) if pd.notna(row[9]) else 0.0
                    tarra = float(str(row[10]).replace(',', '.').strip()) if pd.notna(row[10]) else 0.0
                    lading = float(str(row[11]).replace(',', '.').strip()) if pd.notna(row[11]) else 0.0
                    bruto = float(str(row[12]).replace(',', '.').strip()) if pd.notna(row[12]) else tarra
                    remgewicht = float(str(row[14]).replace(',', '.').strip()) if pd.notna(row[14]) else 0.0
                    
                    wagons.append({
                        "Type": wagon_type, "Volgorde": int(val_col_0), "Kenteken": wagon_nr,
                        "Netto": lading, "Tarra": tarra, "Bruto": bruto, "Lengte": lengte, "Assen": assen, "RemP": remgewicht
                    })
                except:
                    continue
                    
        if not wagons:
            return pd.DataFrame()
            
        df_result = pd.DataFrame(columns=headers)
        for w in wagons:
            row_dict = {
                headers[0]: w['Type'], headers[1]: w['Volgorde'], headers[3]: w['Kenteken'],
                headers[4]: w['Netto'], headers[5]: w['Tarra'], headers[6]: w['Bruto'],
                headers[7]: w['Lengte'], headers[8]: w['Assen'], headers[14]: w['RemP']
            }
            df_result = pd.concat([df_result, pd.DataFrame([row_dict])], ignore_index=True)
        return df_result
    except Exception as e:
        st.error(f"Fout bij verwerking Strabag Excel: {e}")
        return pd.DataFrame()

# --- MOTOR 6: BURANDO EXCEL CONVERTER ---
def burando_excel_naar_railcube(excel_file):
    try:
        excel_file.seek(0)
        xl = pd.ExcelFile(excel_file, engine='openpyxl')
        target_sheet = None
        for sheet in xl.sheet_names:
            if "LAADLIJST" in sheet.upper() or "PETROL" in sheet.upper():
                target_sheet = sheet
                break
        if not target_sheet:
            target_sheet = xl.sheet_names[0]
            
        df_raw = xl.parse(sheet_name=target_sheet, header=None)
        wagons = []
        for idx, row in df_raw.iterrows():
            val_col_0 = str(row[0]).strip() if pd.notna(row[0]) else ""
            if val_col_0.isdigit() and pd.notna(row[2]):
                try:
                    volgorde = int(val_col_0)
                    wagon_raw = str(row[2]).strip()
                    wagon_clean = re.sub(r'[\s-]', '', wagon_raw)
                    if len(wagon_clean) < 11:
                        continue
                        
                    tarra_kg = float(str(row[4]).replace(',', '.').strip()) if pd.notna(row[4]) else 0.0
                    tarra_ton = tarra_kg / 1000.0
                    
                    wagons.append({
                        "Type": "Ketelwagen", "Volgorde": volgorde, "Kenteken": wagon_clean,
                        "Netto": 0.0, "Tarra": tarra_ton, "Bruto": tarra_ton, "Assen": 4
                    })
                except:
                    continue
                    
        if not wagons:
            return pd.DataFrame()
            
        df_result = pd.DataFrame(columns=headers)
        for w in wagons:
            row_dict = {
                headers[0]: w['Type'], headers[1]: w['Volgorde'], headers[3]: w['Kenteken'],
                headers[4]: w['Netto'], headers[5]: w['Tarra'], headers[6]: w['Bruto'], headers[8]: w['Assen']
            }
            df_result = pd.concat([df_result, pd.DataFrame([row_dict])], ignore_index=True)
        return df_result
    except Exception as e:
        st.error(f"Fout bij verwerking Burando Excel: {e}")
        return pd.DataFrame()

# 🎨 3. HOOFDSCHERM INRICHTING
col_spacer1, col_main, col_spacer2 = st.columns([1, 2, 1])

with col_main:
    st.title("RailCube PDF Converter")
    st.info("👋 **Welkom!** Kies eerst de bron en upload daarna het bestand.")
    
    st.write("### 🏭 Stap 1: Kies het Type / De Bron")
    keuze_bron = st.selectbox("Van welke partij of locatie is het bestand afkomstig?", ["RTB", "Nieuwe Wagons", "Burando", "Douglas Terminal", "Lineas", "Strabag (Excel)"])
    
    un_keuze = ""
    if keuze_bron == "Douglas Terminal":
        st.write("### 🏷️ Stap 1b: Kies het UN-nummer")
        gekozen_optie = st.radio("Welk product zit er in deze trein?", ["UN 1202 (Diesel/Gasoil)", "UN 1863 (Jet Fuel)"], horizontal=True)
        un_keuze = gekozen_optie.split(" ")[1] 
    
    is_excel = keuze_bron in ["Strabag (Excel)", "Burando", "Nieuwe Wagons"]
    file_type = ["xlsx", "xls"] if is_excel else ["pdf"]
    label_text = f"Sleep de {keuze_bron} {'Excel' if is_excel else 'PDF'} in dit vak"
    
    st.write(f"### 📂 Stap 2: Upload de {keuze_bron} {'Excel' if is_excel else 'PDF'}")
    upped = st.file_uploader(label_text, type=file_type)

# 🎨 4. SFEERBEELD
if not upped:
    st.markdown("---")
    col_img_links, col_img_midden, col_img_rechts = st.columns([2, 3, 2])
    with col_img_midden:
        try:
            st.image("logo.png", caption="Certus Rail Solutions", use_container_width=True)
        except:
            st.write("") 

st.markdown("---")

# 🎨 5. VERWERKING & DOWNLOAD
if upped:
    df = pd.DataFrame()
    if keuze_bron == "RTB":
        df = rtb_pdf_naar_railcube(upped)
    elif keuze_bron == "Nieuwe Wagons":
        df = nieuwe_wagons_excel_naar_railcube(upped)
    elif keuze_bron == "Burando":
        df = burando_excel_naar_railcube(upped)
    elif keuze_bron == "Douglas Terminal":
        df = douglas_pdf_naar_railcube(upped, un_keuze)
    elif keuze_bron == "Lineas":
        df = lineas_pdf_naar_railcube(upped)
    elif keuze_bron == "Strabag (Excel)":
        df = strabag_excel_naar_railcube(upped)

    if not df.empty:
        st.success(f"✅ Succes! Er zijn **{len(df)} wagens** klaar voor import vanuit de {keuze_bron} lijst.")
        st.write("### 📊 Voorbeeld van de Export")
        st.dataframe(df, use_container_width=True)
        
        output = BytesIO()
        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
            df.to_excel(writer, index=False, sheet_name='Wagonlijst')
            workbook  = writer.book
            worksheet = writer.sheets['Wagonlijst']
            header_format = workbook.add_format({'text_wrap': True, 'align': 'center', 'valign': 'vcenter', 'bold': True, 'bg_color': '#D7E4BC', 'border': 1})
            for col_num, value in enumerate(df.columns.values):
                worksheet.write(0, col_num, value, header_format)
                worksheet.set_column(col_num, col_num, 20)

        col_btn1, col_btn2, col_btn3 = st.columns([1, 2, 1])
        with col_btn2:
            st.write("### 💾 Stap 3: Download")
            bestandsnaam = f"{keuze_bron.replace(' ', '_').replace('(', '').replace(')', '')}_RailCube_Import.xlsx"
            
            st.download_button(
                label="📥 Download Excel voor RailCube", 
                data=output.getvalue(), 
                file_name=bestandsnaam,
                use_container_width=True
            )
    else:
        st.error(f"❌ Geen gegevens gevonden. Controleer of je écht een geldig **{keuze_bron}** bestand hebt geüpload.")
