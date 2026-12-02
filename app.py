import base64
from io import BytesIO
import re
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
    # Bv. '22.500' of '8.900.000' -> duizendtalscheidingsteken
    if re.match(r"^\d{1,3}(\.\d{3})+$", s):
      s = s.replace(".", "")

  try:
    return float(s)
  except ValueError:
    return 0.0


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
  st.write("3. **Controleer** de tabel.")
  st.write("4. **Download** de Excel voor RailCube.")
  st.markdown("---")
  st.caption(
      "Operationele Tool v5.5 - Ingebouwde UIC Luhn-validatie & Lineas RID"
  )

# --- DE HERMES HEADERS (Centraal voor alle motoren) ---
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

    # Automatische productdetectie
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


# --- MOTOR 4: LINEAS CONVERTER (PDF) ---
def lineas_pdf_naar_railcube(pdf_file):
  wagons = []
  try:
    pdf_file.seek(0)
    reader = PyPDF2.PdfReader(pdf_file)
    text = ""
    for page in reader.pages:
      text += page.extract_text() + "\n"

    wagon_pattern = re.compile(r"\d{4}\s\d{4}\s\d{3}-\d")
    volgorde = 1
    for line in text.split("\n"):
      wagon_match = wagon_pattern.search(line)
      if wagon_match:
        wagon_nr = wagon_match.group(0).replace(" ", "").replace("-", "")
        if not is_geldig_uic_nummer(wagon_nr):
          continue

        un_nr = "1202" if "1202" in line else ""
        lading = 0.0

        if "28" in line:
          remgewicht = 28
        else:
          rem_match = re.findall(r"\b\d{2}\b", line)
          clean_rem = [
              r for r in rem_match if r not in ["12", "30", str(volgorde)]
          ]
          remgewicht = int(clean_rem[0]) if clean_rem else 0

        wagons.append({
            "Volgorde": volgorde,
            "Kenteken": wagon_nr,
            "Netto": lading,
            "RemP": remgewicht,
            "UN": un_nr,
            "Type": "Ketelwagen",
        })
        volgorde += 1
  except Exception as e:
    st.error(f"Fout bij verwerking Lineas: {e}")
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
        headers[14]: w["RemP"],
        headers[19]: w["UN"],
    })
  return pd.DataFrame(rows, columns=headers).fillna("")


# --- MOTOR 5: STRABAG EXCEL CONVERTER ---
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


# --- MOTOR 6: BURANDO EXCEL CONVERTER ---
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


# --- MOTOR 7: LINEAS RID CONVERTER (NON-HERMES CSV / EXCEL) ---
def lineas_rid_naar_railcube(uploaded_file):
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
    for idx, row in df_raw.iterrows():
      # Sla headerrijen (H1..H15) en kolomtitelrijen over
      col_0 = str(row[0]).strip() if len(row) > 0 and pd.notna(row[0]) else ""
      if not col_0.isdigit():
        continue

      # Rij 15 bevat de kolomnummers '1', '2', '3', '4a'... -> overslaan
      col_3 = str(row[3]).strip() if len(row) > 3 and pd.notna(row[3]) else ""
      if col_0 == "1" and col_3 == "4a":
        continue

      volgorde = int(col_0)
      wagon_raw = str(row[1]).strip() if len(row) > 1 and pd.notna(row[1]) else ""
      wagon_clean = re.sub(r"\D", "", wagon_raw)

      if len(wagon_clean) != 12 or not is_geldig_uic_nummer(wagon_clean):
        continue

      # Kolom 7 (5b): UN Code (bv. 1202, 1863, 1965)
      un_raw = str(row[7]).strip() if len(row) > 7 and pd.notna(row[7]) else ""
      un_match = re.search(r"(\d{4})", un_raw)
      un_nr = un_match.group(1) if un_match else ""

      # Kolom 18 (9): TOTALE MASSA [kg], Kolom 19 (10): MASSA LADING [kg], Kolom 20 (11): GEREMDE MASSA [kg]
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

      # Geremde massa staat in Non-Hermes in kg (bv. 28000 -> 28.0 t), maar als iemand al ton invult (< 200) behouden we die
      rem_ton = (
          round(rem_val / 1000.0, 3) if rem_val >= 200 else round(rem_val, 3)
      )

      # Kolom 21 (12): LENGTE [m]
      lengte_m = (
          parse_eu_getal(row[21], is_duizendtal_punt=False)
          if len(row) > 21
          else 0.0
      )

      # Kolom 22 (13): AANTAL ASSEN
      assen_raw = (
          str(row[22]).split(".")[0].strip()
          if len(row) > 22 and pd.notna(row[22])
          else ""
      )
      assen = int(assen_raw) if assen_raw.isdigit() else 4

      # Kolom 23 (14): LAST C4S (kg)
      c4_kg = (
          parse_eu_getal(row[23], is_duizendtal_punt=True)
          if len(row) > 23
          else 0.0
      )
      c4_ton = round(c4_kg / 1000.0, 3) if c4_kg > 0 else ""

      # Kolom 25 (16): TOEGELATEN SNELHEID
      snelheid_raw = (
          str(row[25]).split(".")[0].strip()
          if len(row) > 25 and pd.notna(row[25])
          else ""
      )
      snelheid = int(snelheid_raw) if snelheid_raw.isdigit() else ""

      # Kolom 26 (17): D4 / E4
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
    st.error(f"Fout bij verwerking Lineas RID: {e}")
    return pd.DataFrame()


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
          "Lineas",
          "Lineas RID",
          "Strabag (Excel)",
      ],
  )

  un_keuze = ""
  if keuze_bron == "Douglas Terminal":
    st.write("### 🏷️ Stap 1b: Kies het UN-nummer")
    gekozen_optie = st.radio(
        "Welk product zit er in deze trein?",
        ["UN 1863 (Jet Fuel / SAF)", "UN 1202 (Diesel / Gasoil)"],
        horizontal=True,
    )
    un_keuze = gekozen_optie.split(" ")[1]

  if keuze_bron in ["Strabag (Excel)", "Burando", "Nieuwe Wagons"]:
    file_type = ["xlsx", "xls"]
    bestands_label = "Excel"
  elif keuze_bron == "Lineas RID":
    file_type = ["csv", "xlsx", "xls"]
    bestands_label = "CSV / Excel"
  else:
    file_type = ["pdf"]
    bestands_label = "PDF"

  label_text = f"Sleep de {keuze_bron} {bestands_label} in dit vak"

  st.write(f"### 📂 Stap 2: Upload de {keuze_bron} {bestands_label}")
  upped = st.file_uploader(label_text, type=file_type)

# 🎨 4. SFEERBEELD
if not upped:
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
  elif keuze_bron == "Lineas RID":
    df = lineas_rid_naar_railcube(upped)
  elif keuze_bron == "Strabag (Excel)":
    df = strabag_excel_naar_railcube(upped)

  if not df.empty:
    st.success(
        f"✅ Succes! Er zijn **{len(df)} wagens** klaargezet voor import vanuit de"
        f" {keuze_bron} lijst."
    )
    st.write("### 📊 Voorbeeld van de Export")
    st.dataframe(df, use_container_width=True)

    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
      df.to_excel(writer, index=False, sheet_name="Wagonlijst")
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
          use_container_width=True,
      )
  else:
    st.error(
        f"❌ Geen geldige wagengegevens gevonden. Controleer of je een ingevuld **{keuze_bron}** bestand hebt geüpload."
    )
