import base64
from datetime import datetime
from io import BytesIO
import re
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
import pandas as pd
import PyPDF2
import streamlit as st

# 🎨 1. PAGINA INSTELLINGEN
st.set_page_config(
    page_title="Certus - PDF Import Tool", page_icon="🚂", layout="wide"
)


# --- 🛡️ UIC LUHN CHECKSUM VALIDATOR ---
def is_geldig_uic_nummer(wagon_12cijfers: str) -> bool:
  """Controleert of een 12-cijferig nummer voldoet aan het officiële UIC Luhn-controlecijfer."""
  if not wagon_12cijfers.isdigit() or len(wagon_12cijfers) != 12:
    return False

  digits = [int(d) for d in wagon_12cijfers]
  weights = [2, 1, 2, 1, 2, 1, 2, 1, 2, 1, 2]

  total_sum = 0
  for d, w in zip(digits[:11], weights):
    prod = d * w
    total_sum += (prod // 10) + (prod % 10)

  berekend_controlecijfer = (10 - (total_sum % 10)) % 10
  return berekend_controlecijfer == digits[11]


# --- 🔢 HULPFUNCTIE EUROPESE GETALLEN ---
def parse_eu_getal(val, is_duizendtal_punt: bool = False) -> float:
  """Zet Europese getalnotaties (komma's, duizendtalpunten) veilig om naar float."""
  if pd.isna(val):
    return 0.0
  s = str(val).strip().replace(" ", "")
  if not s:
    return 0.0

  if "." in s and "," in s:
    s = s.replace(".", "").replace(",", ".")
  elif "," in s:
    s = s.replace(",", ".")
  elif "." in s and is_duizendtal_punt:
    if re.match(r"^\d{1,3}(\.\d{3})+$", s):
      s = s.replace(".", "")

  try:
    return float(s)
  except ValueError:
    return 0.0


def safe_float(val) -> float:
  """Zet een waarde veilig om naar float zonder NaN-fouten."""
  num = pd.to_numeric(val, errors="coerce")
  return 0.0 if pd.isna(num) else float(num)


def map_container_iso_type(cont_type_raw: str, cont_code_raw: str) -> str:
  """Vertaalt DFDS containertype naar ISO-code (bv. 25G1 / 22G1 / 45G1)."""
  t_up = str(cont_type_raw).upper()
  c_up = str(cont_code_raw).strip().upper()
  if re.match(r"^[234][025][A-Z0-9]{2}$", c_up):
    return c_up
  if "45" in t_up:
    return "45G1"
  if "40" in t_up:
    return "45G1" if ("HIGH" in t_up or "HC" in t_up) else "42G1"
  if "30" in t_up:
    return "32G1"
  if "20" in t_up:
    return "25G1" if ("HIGH" in t_up or "HC" in t_up) else "22G1"
  return c_up if c_up else "25G1"


# --- ✨ MAGISCHE START ANIMATIE ✨ ---
def speel_certus_animatie():
  if "animatie_gespeeld" not in st.session_state:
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
    except Exception:
      st.warning("⚠️ Animatie tip: Ik kan 'logo.png' niet vinden.")


speel_certus_animatie()
# ------------------------------------

# 🎨 2. ZIJBALK (SIDEBAR)
with st.sidebar:
  try:
    st.image("logo.png", width=180)
  except Exception:
    st.write("🚂 **Certus Rail Solutions**")

  st.markdown("---")
  st.header("📌 Hoe werkt het?")
  st.write("1. **Kies** de juiste bron in het hoofdmenu.")
  st.write("2. **Upload** het gevraagde bestand.")
  st.write("3. **Controleer** (en bewerk evt.) de tabel.")
  st.write("4. **Download** de Excel voor RailCube.")
  st.markdown("---")
  st.caption(
      "Operationele Tool v6.8 - RTB Import & DFDS Volvo (HUPAC Manifest"
      " Structuur)"
  )

# --- DE HERMES HEADERS (Centraal voor alle reguliere motoren) ---
headers = [
    "Type\nType\nType",
    "Volgorde van de wagens\nOrdre de wagons\nWagons Order",
    "Goedkeuring materiaal\nApprobation matériel\nApprouval material",
    (
        "Kenteken wagon (12cijfers)\nImmatriculation de wagon (12"
        " chiffres)\nvehicale registration number (12 figures)"
    ),
    "Netto Gewicht\nPoids nette\nNet Weight",
    "Tarra Gewicht\nPoids Tare\nTare Weight",
    "Bruto Gewicht\nPoids Brut\nGross weight",
    "Lengte\nLongueur\nLength",
    "Assen\nEssieux\nAxes",
    "Positie handrem\nPosition du frein\nPosition handbrake",
    "Gewicht handrem\nPoids frein à main\nWeight handbrake",
    (
        "Soort rem (manueel-autom)\nType de frein (manuel-automatique)\nType"
        " brake (manuel-autom)"
    ),
    (
        "Geremd gewicht ledig (ton)\nPoids frein à vide (tonnes)\nBraked weight"
        " empty (ton)"
    ),
    "Omstelgewicht\nPoids pivot\nWeight divider",
    (
        "Geremd gewicht beladen (ton)\nPoids frein à chargé (tonnes)\nBraked"
        " weight loaded (ton)"
    ),
    (
        "Revisiedatum op wagon\nDate de révision du wagon\nRevision"
        " date"
    ),
    "Snelheid\nVitesse\nSpeed",
    "C4\nC4\nC4",
    "D4\nD4\nD4",
    "UN Nummer",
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

    lines = text.split("\n")
    for line in lines:
      match = re.search(
          r"^\s*(\d+?)\s*(\d{2})\s*(\d{2})\s*(\d{4})\s*(\d{3}-\d)\s+([A-Za-z]+)\s+(.*)",
          line,
      )
      if match:
        pos = int(match.group(1))
        w_nr = (
            match.group(2)
            + match.group(3)
            + match.group(4)
            + match.group(5).replace("-", "")
        )
        w_type = match.group(6)
        rest_van_regel = match.group(7)

        if not is_geldig_uic_nummer(w_nr):
          continue

        un_match = re.search(r"UN\s*(\d{4})", line)
        un_nr = un_match.group(1) if un_match else ""

        nums = re.findall(r"\d+", rest_van_regel)
        idx_lengte = -1
        for i, n in enumerate(nums):
          if float(n) >= 100:
            idx_lengte = i
            break

        if idx_lengte != -1 and len(nums) >= idx_lengte + 4:
          lengte_dm = float(nums[idx_lengte])
          tara_val = float(nums[idx_lengte + 1])
          val2 = float(nums[idx_lengte + 2])
          val3 = float(nums[idx_lengte + 3])

          if abs((tara_val + val2) - val3) <= 10:
            tarra_kg = tara_val
            lading_kg = val2
            bruto_kg = val3
            rem_p_kg = (
                float(nums[idx_lengte + 4])
                if len(nums) > idx_lengte + 4
                else 0.0
            )
          else:
            tarra_kg = tara_val
            bruto_kg = val2
            lading_kg = bruto_kg - tarra_kg
            rem_p_kg = val3

          assen_str = str(nums[idx_lengte - 1]) if idx_lengte > 0 else "4"
          assen = int(assen_str[-1])

          wagons.append({
              "Type": w_type,
              "Volgorde": pos,
              "Kenteken": w_nr,
              "Netto": lading_kg / 1000.0,
              "Tarra": tarra_kg / 1000.0,
              "Bruto": bruto_kg / 1000.0,
              "Lengte": lengte_dm / 10.0,
              "Assen": assen,
              "RemP": rem_p_kg / 1000.0,
              "UN": un_nr,
          })
  except Exception as e:
    st.error(f"Fout bij verwerking RTB: {e}")
    return pd.DataFrame()

  if not wagons:
    return pd.DataFrame()

  rows = []
  for w in wagons:
    rows.append({
        headers[0]: w["Type"],
        headers[1]: w["Volgorde"],
        headers[3]: w["Kenteken"],
        headers[4]: w["Netto"],
        headers[5]: w["Tarra"],
        headers[6]: w["Bruto"],
        headers[7]: w["Lengte"],
        headers[8]: w["Assen"],
        headers[14]: w["RemP"],
        headers[19]: w["UN"],
    })
  return pd.DataFrame(rows, columns=headers).fillna("")


# --- MOTOR 2: NIEUWE WAGONS CONVERTER (EXCEL VERSIE) ---
def nieuwe_wagons_excel_naar_railcube(excel_file):
  try:
    excel_file.seek(0)
    xl = pd.ExcelFile(excel_file, engine="openpyxl")
    df_raw = xl.parse(sheet_name=xl.sheet_names[0], header=None)

    wagons = []
    for idx, row in df_raw.iterrows():
      val_col_0 = str(row[0]).strip() if pd.notna(row[0]) else ""
      if val_col_0.isdigit() and pd.notna(row[1]):
        try:
          volgorde = int(val_col_0)
          wagon_raw = str(row[1]).strip()
          wagon_clean = "".join(filter(str.isdigit, wagon_raw))

          if len(wagon_clean) != 12:
            continue

          lengte_dm = (
              float(str(row[2]).replace(",", ".").strip())
              if pd.notna(row[2])
              else 199.0
          )
          netto_q = (
              float(str(row[3]).replace(",", ".").strip())
              if pd.notna(row[3])
              else 0.0
          )
          massa_tot_q = (
              float(str(row[4]).replace(",", ".").strip())
              if pd.notna(row[4])
              else 210.0
          )
          frein_t = (
              float(str(row[5]).replace(",", ".").strip())
              if pd.notna(row[5])
              else 21.0
          )
          handrem_t = (
              float(str(row[7]).replace(",", ".").strip())
              if pd.notna(row[7])
              else 23.0
          )

          netto_ton = netto_q / 10.0
          bruto_ton = massa_tot_q / 10.0
          tarra_ton = bruto_ton - netto_ton

          if tarra_ton <= 0:
            tarra_ton = bruto_ton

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
              "Type": "Wagon",
          })
        except Exception:
          continue

    if not wagons:
      return pd.DataFrame()

    rows = []
    for w in wagons:
      rows.append({
          headers[0]: w["Type"],
          headers[1]: w["Volgorde"],
          headers[3]: w["Kenteken"],
          headers[4]: w["Netto"],
          headers[5]: w["Tarra"],
          headers[6]: w["Bruto"],
          headers[7]: w["Lengte"],
          headers[8]: w["Assen"],
          headers[12]: w["RemP"],
          headers[10]: w["RemHand"],
      })
    return pd.DataFrame(rows, columns=headers).fillna("")
  except Exception as e:
    st.error(f"Fout bij verwerking Nieuwe Wagons Excel: {e}")
    return pd.DataFrame()


# --- MOTOR 3: DOUGLAS CONVERTER ---
def douglas_pdf_naar_railcube(pdf_file, un_code):
  wagons = []
  try:
    pdf_file.seek(0)
    reader = PyPDF2.PdfReader(pdf_file)
    full_text = ""
    for page in reader.pages:
      page_txt = page.extract_text()
      if page_txt:
        full_text += page_txt + "\n"

    if not un_code:
      if "JET" in full_text.upper() or "SAF" in full_text.upper():
        un_code = "1863"
      elif "DIESEL" in full_text.upper() or "GASOIL" in full_text.upper():
        un_code = "1202"

    cleaned_text = (
        full_text.replace("\xa0", " ")
        .replace("–", "-")
        .replace("—", "-")
        .replace("−", "-")
    )

    volgorde = 1
    for line in cleaned_text.split("\n"):
      line = line.strip()
      if (
          not line
          or "Totals" in line
          or "Wagon-number" in line
          or "Density" in line
          or "dated" in line
      ):
        continue

      wagon_match = re.search(
          r"\b(3\d\s*\d{2}\s*\d{4}\s*\d{3}[\s\-]\d)\b", line
      )
      if not wagon_match:
        wagon_match = re.search(
            r"(\d{2}\s*\d{2}\s*\d{4}\s*\d{3}[\s\-]\d)", line
        )

      if not wagon_match:
        continue

      wagon_raw = wagon_match.group(1)
      wagon_clean = re.sub(r"[\s\.\-]", "", wagon_raw)

      if len(wagon_clean) != 12 or not is_geldig_uic_nummer(wagon_clean):
        continue

      rest_line = line[wagon_match.end() :]
      num_matches = re.findall(r"\b\d+(?:[.,]\d+)?\b", rest_line)

      loaded_tonnes = 0.0
      if num_matches:
        parsed_numbers = []
        for nm in num_matches:
          val_str = nm.replace(" ", "")
          if "." in val_str and "," in val_str:
            val_str = val_str.replace(".", "").replace(",", ".")
            val = float(val_str)
          elif "." in val_str:
            val = float(val_str)
            if val > 1000:
              val = val / 1000.0
          elif "," in val_str:
            val = float(val_str.replace(",", "."))
            if val > 1000:
              val = val / 1000.0
          else:
            val = float(val_str)
            if val > 1000:
              val = val / 1000.0
          parsed_numbers.append(val)

        if len(parsed_numbers) >= 2:
          loaded_tonnes = parsed_numbers[1]
        elif len(parsed_numbers) == 1:
          loaded_tonnes = parsed_numbers[0]

      wagons.append({
          "Type": "Ketelwagen",
          "Volgorde": volgorde,
          "Kenteken": wagon_clean,
          "Netto": round(loaded_tonnes, 3),
          "UN": un_code,
      })
      volgorde += 1

  except Exception as e:
    st.error(f"Fout bij verwerking Douglas: {e}")
    return pd.DataFrame()

  if not wagons:
    return pd.DataFrame()

  rows = []
  for w in wagons:
    rows.append({
        headers[0]: w["Type"],
        headers[1]: w["Volgorde"],
        headers[3]: w["Kenteken"],
        headers[4]: w["Netto"],
        headers[19]: w["UN"],
    })
  return pd.DataFrame(rows, columns=headers).fillna("")


# --- MOTOR 4: STRABAG EXCEL CONVERTER ---
def strabag_excel_naar_railcube(excel_file):
  try:
    excel_file.seek(0)
    xl = pd.ExcelFile(excel_file, engine="openpyxl")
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
          d1 = str(row[1]).split(".")[0].strip().zfill(2)
          d2 = str(row[2]).split(".")[0].strip().zfill(2)
          d3 = str(row[3]).split(".")[0].strip().zfill(4)
          d4 = str(row[4]).split(".")[0].strip().zfill(3)
          d5 = str(row[5]).split(".")[0].strip()
          wagon_nr = f"{d1}{d2}{d3}{d4}{d5}"

          if len(wagon_nr) != 12:
            continue

          wagon_type = str(row[6]).strip() if pd.notna(row[6]) else "Kgs"
          assen = (
              int(str(row[7]).split(".")[0])
              if pd.notna(row[7]) and str(row[7]).split(".")[0].isdigit()
              else 4
          )

          lengte = (
              float(str(row[9]).replace(",", ".").strip())
              if pd.notna(row[9])
              else 0.0
          )
          tarra = (
              float(str(row[10]).replace(",", ".").strip())
              if pd.notna(row[10])
              else 0.0
          )
          lading = (
              float(str(row[11]).replace(",", ".").strip())
              if pd.notna(row[11])
              else 0.0
          )
          bruto = (
              float(str(row[12]).replace(",", ".").strip())
              if pd.notna(row[12])
              else tarra
          )
          remgewicht = (
              float(str(row[14]).replace(",", ".").strip())
              if pd.notna(row[14])
              else 0.0
          )

          wagons.append({
              "Type": wagon_type,
              "Volgorde": int(val_col_0),
              "Kenteken": wagon_nr,
              "Netto": lading,
              "Tarra": tarra,
              "Bruto": bruto,
              "Lengte": lengte,
              "Assen": assen,
              "RemP": remgewicht,
          })
        except Exception:
          continue

    if not wagons:
      return pd.DataFrame()

    rows = []
    for w in wagons:
      rows.append({
          headers[0]: w["Type"],
          headers[1]: w["Volgorde"],
          headers[3]: w["Kenteken"],
          headers[4]: w["Netto"],
          headers[5]: w["Tarra"],
          headers[6]: w["Bruto"],
          headers[7]: w["Lengte"],
          headers[8]: w["Assen"],
          headers[14]: w["RemP"],
      })
    return pd.DataFrame(rows, columns=headers).fillna("")
  except Exception as e:
    st.error(f"Fout bij verwerking Strabag Excel: {e}")
    return pd.DataFrame()


# --- MOTOR 5: BURANDO EXCEL CONVERTER ---
def burando_excel_naar_railcube(excel_file):
  try:
    excel_file.seek(0)
    xl = pd.ExcelFile(excel_file, engine="openpyxl")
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
          wagon_clean = re.sub(r"[\s-]", "", wagon_raw)
          if len(wagon_clean) != 12:
            continue

          tarra_kg = (
              float(str(row[4]).replace(",", ".").strip())
              if pd.notna(row[4])
              else 0.0
          )
          tarra_ton = tarra_kg / 1000.0

          wagons.append({
              "Type": "Ketelwagen",
              "Volgorde": volgorde,
              "Kenteken": wagon_clean,
              "Netto": 0.0,
              "Tarra": tarra_ton,
              "Bruto": tarra_ton,
              "Assen": 4,
          })
        except Exception:
          continue

    if not wagons:
      return pd.DataFrame()

    rows = []
    for w in wagons:
      rows.append({
          headers[0]: w["Type"],
          headers[1]: w["Volgorde"],
          headers[3]: w["Kenteken"],
          headers[4]: w["Netto"],
          headers[5]: w["Tarra"],
          headers[6]: w["Bruto"],
          headers[8]: w["Assen"],
      })
    return pd.DataFrame(rows, columns=headers).fillna("")
  except Exception as e:
    st.error(f"Fout bij verwerking Burando Excel: {e}")
    return pd.DataFrame()


# --- MOTOR 6: LINEAS NON-HERMES CONVERTER (CSV / EXCEL) ---
def lineas_non_hermes_naar_railcube(uploaded_file):
  try:
    uploaded_file.seek(0)
    filename = uploaded_file.name.lower()

    if filename.endswith(".csv"):
      try:
        df_raw = pd.read_csv(
            uploaded_file, sep=";", header=None, dtype=str, encoding="utf-8-sig"
        )
        if df_raw.shape[1] < 5:
          uploaded_file.seek(0)
          df_raw = pd.read_csv(
              uploaded_file, sep=",", header=None, dtype=str, encoding="utf-8-sig"
          )
      except UnicodeDecodeError:
        uploaded_file.seek(0)
        df_raw = pd.read_csv(
            uploaded_file, sep=";", header=None, dtype=str, encoding="latin-1"
        )
    else:
      xl = pd.ExcelFile(uploaded_file, engine="openpyxl")
      df_raw = xl.parse(sheet_name=xl.sheet_names[0], header=None, dtype=str)

    wagons = []
    waarschuwingen = []

    for idx, row in df_raw.iterrows():
      col_0 = str(row[0]).strip() if len(row) > 0 and pd.notna(row[0]) else ""
      if not col_0.isdigit():
        continue

      col_3 = str(row[3]).strip() if len(row) > 3 and pd.notna(row[3]) else ""
      if col_0 == "1" and col_3 == "4a":
        continue

      volgorde = int(col_0)
      wagon_raw = str(row[1]).strip() if len(row) > 1 and pd.notna(row[1]) else ""
      if not wagon_raw:
        continue

      if "E+" in wagon_raw.upper():
        try:
          sci_val = int(round(float(wagon_raw.replace(",", "."))))
          wagon_clean = str(sci_val).zfill(12)
          waarschuwingen.append(
              f"Rij {volgorde}: wagonnummer `{wagon_raw}` stond in Excel-notatie en is omgezet naar `{wagon_clean}`. Vul de laatste 6 cijfers indien nodig even aan in de tabel hieronder."
          )
        except ValueError:
          continue
      else:
        wagon_clean = re.sub(r"\D", "", wagon_raw)
        if len(wagon_clean) != 12:
          continue
        if not is_geldig_uic_nummer(wagon_clean):
          waarschuwingen.append(
              f"Rij {volgorde}: let op, wagonnummer `{wagon_clean}` heeft een afwijkend UIC-controlecijfer."
          )

      un_raw = str(row[7]).strip() if len(row) > 7 and pd.notna(row[7]) else ""
      un_match = re.search(r"(\d{4})", un_raw)
      un_nr = un_match.group(1) if un_match else ""

      bruto_kg = (
          parse_eu_getal(row[18], is_duizendtal_punt=True)
          if len(row) > 18
          else 0.0
      )
      netto_kg = (
          parse_eu_getal(row[19], is_duizendtal_punt=True)
          if len(row) > 19
          else 0.0
      )
      rem_val = (
          parse_eu_getal(row[20], is_duizendtal_punt=True)
          if len(row) > 20
          else 0.0
      )

      bruto_ton = round(bruto_kg / 1000.0, 3) if bruto_kg > 0 else 0.0
      netto_ton = round(netto_kg / 1000.0, 3) if netto_kg > 0 else 0.0
      tarra_ton = (
          round(bruto_ton - netto_ton, 3)
          if bruto_ton >= netto_ton and bruto_ton > 0
          else 0.0
      )

      rem_ton = (
          round(rem_val / 1000.0, 3) if rem_val >= 200 else round(rem_val, 3)
      )

      lengte_m = (
          parse_eu_getal(row[21], is_duizendtal_punt=False)
          if len(row) > 21
          else 0.0
      )

      assen_raw = (
          str(row[22]).split(".")[0].strip()
          if len(row) > 22 and pd.notna(row[22])
          else ""
      )
      assen = int(assen_raw) if assen_raw.isdigit() else 4

      c4_kg = (
          parse_eu_getal(row[23], is_duizendtal_punt=True)
          if len(row) > 23
          else 0.0
      )
      c4_ton = round(c4_kg / 1000.0, 3) if c4_kg > 0 else ""

      snelheid_raw = (
          str(row[25]).split(".")[0].strip()
          if len(row) > 25 and pd.notna(row[25])
          else ""
      )
      snelheid = int(snelheid_raw) if snelheid_raw.isdigit() else ""

      d4_raw = str(row[26]).strip() if len(row) > 26 and pd.notna(row[26]) else ""
      if d4_raw:
        d4_num = parse_eu_getal(d4_raw, is_duizendtal_punt=True)
        d4_val = round(d4_num / 1000.0, 3) if d4_num >= 1000 else d4_raw
      else:
        d4_val = ""

      wagon_type = "Ketelwagen" if un_nr else "Wagon"

      wagons.append({
          "Type": wagon_type,
          "Volgorde": volgorde,
          "Kenteken": wagon_clean,
          "Netto": netto_ton,
          "Tarra": tarra_ton,
          "Bruto": bruto_ton,
          "Lengte": lengte_m,
          "Assen": assen,
          "RemP": rem_ton,
          "Snelheid": snelheid,
          "C4": c4_ton,
          "D4": d4_val,
          "UN": un_nr,
      })

    if waarschuwingen:
      st.warning(
          "⚠️ **Aandachtspunt bij wagonnummers:**\n\n"
          + "\n".join(f"- {w}" for w in waarschuwingen)
      )

    if not wagons:
      return pd.DataFrame()

    rows = []
    for w in wagons:
      rows.append({
          headers[0]: w["Type"],
          headers[1]: w["Volgorde"],
          headers[3]: w["Kenteken"],
          headers[4]: w["Netto"],
          headers[5]: w["Tarra"],
          headers[6]: w["Bruto"],
          headers[7]: w["Lengte"],
          headers[8]: w["Assen"],
          headers[14]: w["RemP"],
          headers[16]: w["Snelheid"],
          headers[17]: w["C4"],
          headers[18]: w["D4"],
          headers[19]: w["UN"],
      })
    return pd.DataFrame(rows, columns=headers).fillna("")
  except Exception as e:
    st.error(f"Fout bij verwerking Lineas Non-Hermes: {e}")
    return pd.DataFrame()


# --- MOTOR 7: DFDS (VOLVO) CONVERTER -> HUPAC / STUKWERKERS MANIFEST STRUCTUUR ---
def dfds_volvo_naar_hupac_manifest(uploaded_files, afhaling_keuze):
  try:
    if not uploaded_files:
      return pd.DataFrame(), pd.DataFrame(), 0, False, 0, 0, ""

    vs_dfs = []
    vv_dfs = []
    other_dfs = []
    gezien_bestanden = set()
    heeft_pdf = False
    gevonden_datum = ""

    for f_obj in uploaded_files:
      fname = f_obj.name
      fname_up = fname.upper()

      if fname in gezien_bestanden:
        continue
      gezien_bestanden.add(fname)

      if not gevonden_datum:
        m_date = re.search(r"(\d{2}-\d{2}-\d{4})", fname)
        if m_date:
          gevonden_datum = m_date.group(1)

      if fname_up.endswith(".PDF"):
        heeft_pdf = True
        continue

      f_obj.seek(0)
      xl = pd.ExcelFile(f_obj, engine="openpyxl")
      df = xl.parse(sheet_name=xl.sheet_names[0], dtype=str)
      df.columns = [str(c).strip() for c in df.columns]

      if re.search(r"\bVS\b", fname_up):
        vs_dfs.append(df)
      elif re.search(r"\bVV\b", fname_up):
        vv_dfs.append(df)
      else:
        other_dfs.append(df)

    if not gevonden_datum:
      gevonden_datum = datetime.now().strftime("%d-%m-%Y")

    def opschonen_container_df(df_in):
      if df_in.empty:
        return pd.DataFrame()
      wagon_col = next(
          (c for c in df_in.columns if "WAGON" in c.upper()), None
      )
      if not wagon_col:
        return pd.DataFrame()

      df_c = df_in.copy()
      df_c[wagon_col] = (
          df_c[wagon_col]
          .fillna("")
          .astype(str)
          .apply(lambda x: re.sub(r"\D", "", x.split(".")[0]))
      )
      df_c = df_c[df_c[wagon_col].str.len() == 12].copy()

      if "Container Number" in df_c.columns:
        df_c = df_c.drop_duplicates(
            subset=[wagon_col, "Container Number"]
        ).copy()
      return df_c

    df_vs = opschonen_container_df(
        pd.concat(vs_dfs, ignore_index=True) if vs_dfs else pd.DataFrame()
    )
    df_vv = opschonen_container_df(
        pd.concat(vv_dfs, ignore_index=True) if vv_dfs else pd.DataFrame()
    )
    df_other = opschonen_container_df(
        pd.concat(other_dfs, ignore_index=True) if other_dfs else pd.DataFrame()
    )

    # Spoor 1 = VS (A1..D1) + eerste 11 VV-wagens (E1..O1)
    # Spoor 2 = overige VV-wagens (A2..O2)
    if not df_vs.empty or not df_vv.empty:
      vv_wagons_ordered = (
          list(dict.fromkeys(df_vv["Wagon Number"].tolist()))
          if not df_vv.empty
          else []
      )
      spoor1_vv_set = set(vv_wagons_ordered[:11])
      spoor2_vv_set = set(vv_wagons_ordered[11:])

      df_vv_spoor1 = (
          df_vv[df_vv["Wagon Number"].isin(spoor1_vv_set)]
          if not df_vv.empty
          else pd.DataFrame()
      )
      df_vv_spoor2 = (
          df_vv[df_vv["Wagon Number"].isin(spoor2_vv_set)]
          if not df_vv.empty
          else pd.DataFrame()
      )

      df_spoor1 = pd.concat([df_vs, df_vv_spoor1], ignore_index=True)
      df_spoor2 = df_vv_spoor2.copy()
    else:
      other_wagons_ordered = (
          list(dict.fromkeys(df_other["Wagon Number"].tolist()))
          if not df_other.empty
          else []
      )
      spoor1_set = set(other_wagons_ordered[:15])
      spoor2_set = set(other_wagons_ordered[15:])
      df_spoor1 = (
          df_other[df_other["Wagon Number"].isin(spoor1_set)]
          if not df_other.empty
          else pd.DataFrame()
      )
      df_spoor2 = (
          df_other[df_other["Wagon Number"].isin(spoor2_set)]
          if not df_other.empty
          else pd.DataFrame()
      )

    if "Omgekeerde Afhaling" in afhaling_keuze:
      df_combined = pd.concat([df_spoor2, df_spoor1], ignore_index=True)
    else:
      df_combined = pd.concat([df_spoor1, df_spoor2], ignore_index=True)

    if df_combined.empty:
      return pd.DataFrame(), pd.DataFrame(), 0, heeft_pdf, 0, 0, gevonden_datum

    manifest_rows = []
    undg_rows = []
    wagon_seq_map = {}
    pos_per_wagon = {}
    next_seq = 1

    for _, row in df_combined.iterrows():
      w_nr = str(row.get("Wagon Number", "")).strip()
      if len(w_nr) != 12:
        continue

      if w_nr not in wagon_seq_map:
        wagon_seq_map[w_nr] = next_seq
        pos_per_wagon[w_nr] = 0
        next_seq += 1

      seq = wagon_seq_map[w_nr]
      pos_per_wagon[w_nr] += 1
      pos = pos_per_wagon[w_nr]

      cont_nr = (
          str(row.get("Container Number", "")).strip()
          if pd.notna(row.get("Container Number"))
          else ""
      )
      cont_type_raw = (
          str(row.get("Container Type", "")).strip()
          if pd.notna(row.get("Container Type"))
          else ""
      )
      cont_code_raw = (
          str(row.get("Container Type Code", "")).strip()
          if pd.notna(row.get("Container Type Code"))
          else ""
      )
      iso_type = map_container_iso_type(cont_type_raw, cont_code_raw)

      tare_kg = int(round(safe_float(row.get("Container Tare Weight", 0))))
      net_kg = int(round(safe_float(row.get("Net Weight", 0))))
      gross_kg = tare_kg + net_kg

      is_empty = ("EMPTY" in cont_type_raw.upper()) or (net_kg == 0)
      fe_status = "Empty" if is_empty else "Full"

      un_raw = (
          re.sub(r"\D", "", str(row.get("UN code", "")).split(".")[0])
          if pd.notna(row.get("UN code"))
          else ""
      )
      undg_flag = "Yes" if un_raw else "No"

      nhm_raw = (
          str(row.get("NHM Code", "")).split(".")[0].strip()
          if pd.notna(row.get("NHM Code"))
          else ""
      )
      goods_desc = (
          "EMPTY CONTAINERS" if is_empty else (nhm_raw if nhm_raw else "CARGO")
      )

      manifest_rows.append({
          "Seq": seq,
          "Wagonnummer": w_nr,
          "Pos": pos,
          "Container": cont_nr,
          "Type": iso_type,
          "F/E": fe_status,
          "Gross Weight": gross_kg,
          "Nett Weight": net_kg,
          "Tare Weight": tare_kg,
          "Seal": "",
          "Origin": "Mercatordok",
          "Discharge": "VOLVO",
          "Operator": "DFDS",
          "Order ref": "",
          "Pickup ref": "",
          "Customer": "Volvo",
          "Goods description": goods_desc,
          "UNDG?": undg_flag,
      })

      if un_raw:
        undg_rows.append({
            "Seq": seq,
            "Wagonnummer": w_nr,
            "Pos": pos,
            "Container": cont_nr,
            "Type": iso_type,
            "F/E": fe_status,
            "Goods Weight": net_kg,
            "Origin": "Mercatordok",
            "Discharge": "VOLVO",
            "Goods description": goods_desc,
            "GEVI": "",
            "UN": un_raw,
            "PG": "",
            "RID Class": "",
            "L.Q.": "",
            "M.P.": "",
        })

    df_manifest = pd.DataFrame(manifest_rows)
    undg_cols = [
        "Seq",
        "Wagonnummer",
        "Pos",
        "Container",
        "Type",
        "F/E",
        "Goods Weight",
        "Origin",
        "Discharge",
        "Goods description",
        "GEVI",
        "UN",
        "PG",
        "RID Class",
        "L.Q.",
        "M.P.",
    ]
    df_undg = pd.DataFrame(undg_rows, columns=undg_cols)

    unieke_wagons = list(wagon_seq_map.keys())
    ongeldige_uic = [w for w in unieke_wagons if not is_geldig_uic_nummer(w)]
    if ongeldige_uic:
      st.warning(
          "⚠️ **Let op UIC-controlecijfer:** Volgende wagonnummers hebben een"
          " afwijkend controlecijfer: "
          + ", ".join(ongeldige_uic)
      )

    n_spoor1 = df_spoor1["Wagon Number"].nunique() if not df_spoor1.empty else 0
    n_spoor2 = df_spoor2["Wagon Number"].nunique() if not df_spoor2.empty else 0

    return (
        df_manifest,
        df_undg,
        len(unieke_wagons),
        heeft_pdf,
        n_spoor1,
        n_spoor2,
        gevonden_datum,
    )
  except Exception as e:
    st.error(f"Fout bij verwerking DFDS (Volvo): {e}")
    return pd.DataFrame(), pd.DataFrame(), 0, False, 0, 0, ""


def maak_hupac_stukwerkers_excel(
    df_manifest: pd.DataFrame, df_undg: pd.DataFrame, datum_str: str
) -> BytesIO:
  """Bouwt de exacte HUPAC / Stukwerkers manifest Excel met kopblok (rijen 1-8), headers op rij 9 en data vanaf rij 10."""
  wb = openpyxl.Workbook()
  ws = wb.active
  ws.title = "Outgoing manifest"

  # Stijlen gelijk aan HUPAC Piadena voorbeeld
  font_title = Font(name="Calibri", size=14, bold=True)
  font_bold = Font(name="Calibri", size=11, bold=True)
  font_reg = Font(name="Calibri", size=11, bold=False)
  fill_header = PatternFill(
      start_color="FFF6BF36", end_color="FFF6BF36", fill_type="solid"
  )
  thin_side = Side(style="thin", color="FF000000")
  border_cell = Border(
      left=thin_side, right=thin_side, top=thin_side, bottom=thin_side
  )

  # Samenvattingsberekeningen voor rijen 1-7
  totaal_cont = len(df_manifest)
  totaal_bruto_kg = int(
      pd.to_numeric(df_manifest["Gross Weight"], errors="coerce").fillna(0).sum()
  )

  def tel_containers(lengte_prefix: str, fe_val: str) -> int:
    mask_len = df_manifest["Type"].astype(str).str.startswith(lengte_prefix)
    mask_fe = df_manifest["F/E"].astype(str) == fe_val
    return int((mask_len & mask_fe).sum())

  vol_20 = tel_containers("2", "Full")
  vol_30 = tel_containers("3", "Full")
  vol_40 = tel_containers("42", "Full")
  vol_45 = tel_containers("45", "Full")

  leeg_20 = tel_containers("2", "Empty")
  leeg_30 = tel_containers("3", "Empty")
  leeg_40 = tel_containers("42", "Empty")
  leeg_45 = tel_containers("45", "Empty")

  totaal_teu = (
      (vol_20 + leeg_20) * 1.0
      + (vol_30 + leeg_30) * 1.5
      + (vol_40 + leeg_40) * 2.0
      + (vol_45 + leeg_45) * 2.0
  )

  datum_compact = datum_str.replace("-", "")
  if len(datum_compact) == 8:
    # dd-mm-yyyy -> yyyymmdd
    datum_compact = f"{datum_compact[4:]}{datum_compact[2:4]}{datum_compact[:2]}"

  # Kopblok (Rijen 1 t/m 8)
  ws.merge_cells("A1:E2")
  ws["A1"] = "Outbound manifest Stukwerkers"
  ws["A1"].font = font_title
  ws["A1"].alignment = Alignment(vertical="center")

  ws["A3"] = "Train"
  ws["A3"].font = font_bold
  ws.merge_cells("B3:H3")
  ws["B3"] = f"Interface Terminal Ghent  / DFDS VOLVO / {datum_str}"
  ws["B3"].font = font_reg

  ws["A4"] = "Departure"
  ws["A4"].font = font_bold
  ws.merge_cells("B4:H4")
  ws["B4"] = f"ETD  {datum_str}"
  ws["B4"].font = font_reg

  ws["A5"] = "Voyage nr"
  ws["A5"].font = font_bold
  ws.merge_cells("B5:C5")
  ws["B5"] = f"VOLVO-{datum_compact}"
  ws["B5"].font = font_reg
  ws["D5"] = "Manifest"
  ws["D5"].font = font_bold

  ws.merge_cells("M1:P1")
  ws["M1"] = "Totaal aantal containers:"
  ws["M1"].font = font_bold
  ws["Q1"] = totaal_cont
  ws["Q1"].font = font_bold

  ws.merge_cells("M2:P2")
  ws["M2"] = "Totaal aantal TEU:"
  ws["M2"].font = font_bold
  ws["Q2"] = totaal_teu
  ws["Q2"].font = font_bold

  ws.merge_cells("M3:P3")
  ws["M3"] = "Totaal brutogewicht (ton):"
  ws["M3"].font = font_bold
  ws["Q3"] = totaal_bruto_kg
  ws["Q3"].font = font_bold

  for col_idx, lbl in [(14, "20ft"), (15, "30ft"), (16, "40ft"), (17, "45ft")]:
    c = ws.cell(5, col_idx, lbl)
    c.font = font_bold
    c.alignment = Alignment(horizontal="center")

  ws["M6"] = "Vol"
  ws["M6"].font = font_bold
  for col_idx, val in [
      (14, vol_20),
      (15, vol_30),
      (16, vol_40),
      (17, vol_45),
  ]:
    ws.cell(6, col_idx, val).font = font_reg

  ws["M7"] = "Leeg"
  ws["M7"].font = font_bold
  for col_idx, val in [
      (14, leeg_20),
      (15, leeg_30),
      (16, leeg_40),
      (17, leeg_45),
  ]:
    ws.cell(7, col_idx, val).font = font_reg

  ws["A8"] = (
      "Transport in accordance with Article 1.1.4.2.1 International ADR/RID"
  )
  ws["A8"].font = Font(name="Calibri", size=10, italic=True)

  # Rij 9: Kolomheaders
  manifest_cols = [
      "Seq",
      "Wagonnummer",
      "Pos",
      "Container",
      "Type",
      "F/E",
      "Gross Weight",
      "Nett Weight",
      "Tare Weight",
      "Seal",
      "Origin",
      "Discharge",
      "Operator",
      "Order ref",
      "Pickup ref",
      "Customer",
      "Goods description",
      "UNDG?",
  ]

  for c_idx, h_text in enumerate(manifest_cols, start=1):
    cell = ws.cell(9, c_idx, h_text)
    cell.font = font_bold
    cell.fill = fill_header
    cell.border = border_cell
    cell.alignment = Alignment(horizontal="center", vertical="center")

  # Rijen 10+: Data
  text_cols_idx = {2, 4, 5, 6, 10, 11, 12, 13, 14, 15, 16, 17, 18}
  weight_cols_idx = {7, 8, 9}

  for r_offset, row_data in df_manifest.iterrows():
    r_num = 10 + int(r_offset)
    for c_idx, col_name in enumerate(manifest_cols, start=1):
      val = row_data.get(col_name, "")
      if c_idx in {1, 3}:
        val = int(safe_float(val))
        cell = ws.cell(r_num, c_idx, val)
        cell.number_format = "General"
      elif c_idx in weight_cols_idx:
        val = int(round(safe_float(val)))
        cell = ws.cell(r_num, c_idx, val)
        cell.number_format = "#,##0"
      else:
        val_str = "" if pd.isna(val) else str(val)
        cell = ws.cell(r_num, c_idx, val_str)
        if c_idx in text_cols_idx:
          cell.number_format = "@"
      cell.font = font_reg
      cell.border = border_cell

  col_widths = {
      "A": 8,
      "B": 18,
      "C": 7,
      "D": 18,
      "E": 10,
      "F": 10,
      "G": 15,
      "H": 15,
      "I": 15,
      "J": 14,
      "K": 16,
      "L": 14,
      "M": 22,
      "N": 16,
      "O": 16,
      "P": 16,
      "Q": 24,
      "R": 10,
  }
  for col_l, width in col_widths.items():
    ws.column_dimensions[col_l].width = width

  # Tabblad 2: UNDG containers (identiek aan HUPAC template)
  ws2 = wb.create_sheet(title="UNDG containers")
  ws2["A1"] = "Outbound UNDG manifest Stukwerkers"
  ws2["A1"].font = font_title
  ws2["A3"] = "Train"
  ws2["A3"].font = font_bold
  ws2["B3"] = '=\'Outgoing manifest\'!B3'
  ws2["A4"] = "Departure"
  ws2["A4"].font = font_bold
  ws2["B4"] = '=\'Outgoing manifest\'!B4'
  ws2["A5"] = "Voyage nr"
  ws2["A5"].font = font_bold
  ws2["B5"] = '=\'Outgoing manifest\'!B5'
  ws2["D5"] = "Manifest"
  ws2["D5"].font = font_bold
  ws2["A8"] = (
      "Transport in accordance with Article 1.1.4.2.1 International ADR/RID"
  )

  undg_cols = [
      "Seq",
      "Wagonnummer",
      "Pos",
      "Container",
      "Type",
      "F/E",
      "Goods Weight",
      "Origin",
      "Discharge",
      "Goods description",
      "GEVI",
      "UN",
      "PG",
      "RID Class",
      "L.Q.",
      "M.P.",
  ]
  for c_idx, h_text in enumerate(undg_cols, start=1):
    cell = ws2.cell(9, c_idx, h_text)
    cell.font = font_bold
    cell.fill = fill_header
    cell.border = border_cell

  if df_undg.empty:
    ws2.cell(10, 1, 0)
    ws2.cell(10, 3, 0)
  else:
    for r_offset, row_data in df_undg.iterrows():
      r_num = 10 + int(r_offset)
      for c_idx, col_name in enumerate(undg_cols, start=1):
        val = row_data.get(col_name, "")
        cell = ws2.cell(r_num, c_idx, "" if pd.isna(val) else val)
        cell.border = border_cell

  out_stream = BytesIO()
  wb.save(out_stream)
  out_stream.seek(0)
  return out_stream


# 🎨 3. HOOFDSCHERM INRICHTING
col_spacer1, col_main, col_spacer2 = st.columns([1, 2, 1])

with col_main:
  st.title("RailCube PDF Converter")
  st.info("👋 **Welkom!** Kies eerst de bron en upload daarna het bestand.")

  st.write("### 🏭 Stap 1: Kies het Type / De Bron")
  keuze_bron = st.selectbox(
      "Van welke partij of locatie is het bestand afkomstig?",
      [
          "Douglas Terminal",
          "RTB",
          "Nieuwe Wagons",
          "Burando",
          "Lineas Non-Hermes",
          "Strabag (Excel)",
          "DFDS (Volvo)",
      ],
  )

  un_keuze = ""
  dfds_afhaling = "Normale Afhaling (Spoor 2 tegen Spoor 1 zetten)"
  upped = None
  upped_dfds_files = []

  if keuze_bron == "Douglas Terminal":
    st.write("### 🏷️ Stap 1b: Kies het UN-nummer")
    gekozen_optie = st.radio(
        "Welk product zit er in deze trein?",
        ["UN 1863 (Jet Fuel / SAF)", "UN 1202 (Diesel / Gasoil)"],
        horizontal=True,
    )
    un_keuze = gekozen_optie.split(" ")[1]

  if keuze_bron == "DFDS (Volvo)":
    st.write("### 🚂 Stap 1b: Kies het type afhaling")
    dfds_afhaling = st.radio(
        "Hoe worden de sporen bij DFDS gekoppeld?",
        [
            "Normale Afhaling (Spoor 2 tegen Spoor 1 zetten)",
            "Omgekeerde Afhaling (Spoor 1 tegen Spoor 2 zetten)",
        ],
        horizontal=True,
    )
    st.write("### 📂 Stap 2: Upload de 2 DFDS Excels + de PDF")
    upped_dfds_files = st.file_uploader(
        "Sleep de VS Excel, VV Excel en de DFDS PDF tegelijk in dit vak",
        type=["xlsx", "xls", "pdf"],
        accept_multiple_files=True,
    )
  else:
    if keuze_bron in ["Strabag (Excel)", "Burando", "Nieuwe Wagons"]:
      file_type = ["xlsx", "xls"]
      bestands_label = "Excel"
    elif keuze_bron == "Lineas Non-Hermes":
      file_type = ["csv", "xlsx", "xls"]
      bestands_label = "CSV / Excel"
    else:
      file_type = ["pdf"]
      bestands_label = "PDF"

    label_text = f"Sleep de {keuze_bron} {bestands_label} in dit vak"

    st.write(f"### 📂 Stap 2: Upload de {keuze_bron} {bestands_label}")
    upped = st.file_uploader(label_text, type=file_type)

# 🎨 4. SFEERBEELD
heeft_upload = bool(upped or upped_dfds_files)
if not heeft_upload:
  st.markdown("---")
  col_img_links, col_img_midden, col_img_rechts = st.columns([2, 3, 2])
  with col_img_midden:
    try:
      st.image(
          "logo.png",
          caption="Certus Rail Solutions",
          use_container_width=True,
      )
    except Exception:
      st.write("")

st.markdown("---")

# 🎨 5. VERWERKING & DOWNLOAD
if heeft_upload:
  df = pd.DataFrame()
  df_undg_dfds = pd.DataFrame()
  aantal_dfds_wagens = 0
  pdf_meegeleverd = False
  n_spoor1 = 0
  n_spoor2 = 0
  dfds_datum = ""

  if keuze_bron == "RTB":
    df = rtb_pdf_naar_railcube(upped)
  elif keuze_bron == "Nieuwe Wagons":
    df = nieuwe_wagons_excel_naar_railcube(upped)
  elif keuze_bron == "Burando":
    df = burando_excel_naar_railcube(upped)
  elif keuze_bron == "Douglas Terminal":
    df = douglas_pdf_naar_railcube(upped, un_keuze)
  elif keuze_bron == "Lineas Non-Hermes":
    df = lineas_non_hermes_naar_railcube(upped)
  elif keuze_bron == "Strabag (Excel)":
    df = strabag_excel_naar_railcube(upped)
  elif keuze_bron == "DFDS (Volvo)":
    (
        df,
        df_undg_dfds,
        aantal_dfds_wagens,
        pdf_meegeleverd,
        n_spoor1,
        n_spoor2,
        dfds_datum,
    ) = dfds_volvo_naar_hupac_manifest(upped_dfds_files, dfds_afhaling)

  if not df.empty:
    if keuze_bron == "DFDS (Volvo)":
      pdf_tag = " + PDF gecontroleerd" if pdf_meegeleverd else ""
      st.success(
          f"✅ Succes! **{aantal_dfds_wagens} wagens** (Spoor 1: {n_spoor1} |"
          f" Spoor 2: {n_spoor2}) met **{len(df)} containers**{pdf_tag}"
          " klaargezet in HUPAC / Stukwerkers manifest-formaat."
      )
      st.info(
          "💡 **RailCube Import Tip:** Kies in *Import load list* bij **Format**"
          " het formaat **`Hupac`** (of jullie eigen **`Volvo DFDS`** template met"
          " *Start Line Wagons = 10*) en laat *Use static product type*"
          " **uitgevinkt**."
      )
    else:
      st.success(
          f"✅ Succes! Er zijn **{len(df)} wagens** klaargezet voor import vanuit de"
          f" {keuze_bron} lijst."
      )

    st.write("### 📊 Voorbeeld van de Export (Klik in een cel om te bewerken)")
    df_export = st.data_editor(
        df, use_container_width=True, num_rows="dynamic"
    )

    if keuze_bron == "DFDS (Volvo)":
      output = maak_hupac_stukwerkers_excel(df_export, df_undg_dfds, dfds_datum)
    else:
      output = BytesIO()
      with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df_export.to_excel(writer, index=False, sheet_name="Wagonlijst")
        workbook = writer.book
        worksheet = writer.sheets["Wagonlijst"]
        header_format = workbook.add_format({
            "text_wrap": True,
            "align": "center",
            "valign": "vcenter",
            "bold": True,
            "bg_color": "#D7E4BC",
            "border": 1,
        })
        text_format = workbook.add_format({"num_format": "@"})
        for col_num, value in enumerate(df_export.columns.values):
          worksheet.write(0, col_num, value, header_format)
          if col_num == 3:
            worksheet.set_column(col_num, col_num, 22, text_format)
          else:
            worksheet.set_column(col_num, col_num, 20)

    col_btn1, col_btn2, col_btn3 = st.columns([1, 2, 1])
    with col_btn2:
      st.write("### 💾 Stap 3: Download")
      bestandsnaam = f"{keuze_bron.replace(' ', '_').replace('(', '').replace(')', '')}_RailCube_Import.xlsx"

      st.download_button(
          label="📥 Download Excel voor RailCube",
          data=output.getvalue(),
          file_name=bestandsnaam,
          use_container_width=True,
      )
  else:
    st.error(
        f"❌ Geen geldige wagengegevens gevonden. Controleer of je een geldig ingevuld **{keuze_bron}** bestand hebt geüpload."
    )
