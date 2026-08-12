# --- MOTOR 2: NIEUWE WAGONS CONVERTER (Robuust) ---
def nieuwe_wagons_pdf_naar_railcube(pdf_file):
    wagons = []
    try:
        reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text() + "\n"
            
        lines = text.split('\n')
        volgorde = 1
        for line in lines:
            # Zoek naar een 12-cijferig wagonnummer in de regel
            wagon_match = re.search(r'\b(\d{12})\b', line)
            if wagon_match:
                w_nr = wagon_match.group(1)
                
                # Haal alle getallen uit de regel om lengte, massa's en remmen te vangen
                nums = re.findall(r'-?\d+', line)
                # Filter getallen eruit die het wagonnummer zelf zijn (of opgesplitst)
                nums_clean = [int(n) for n in nums if len(n) < 10]
                
                lengte_dm = float(nums_clean[0]) if len(nums_clean) > 0 else 199.0
                netto_q = float(nums_clean[1]) if len(nums_clean) > 1 else 0.0
                massa_tot_q = float(nums_clean[2]) if len(nums_clean) > 2 else 210.0
                frein_t = float(nums_clean[3]) if len(nums_clean) > 3 else 21.0
                handrem_t = float(nums_clean[5]) if len(nums_clean) > 5 else 23.0
                
                netto_ton = netto_q / 10.0
                bruto_ton = massa_tot_q / 10.0
                tarra_ton = bruto_ton - netto_ton
                if tarra_ton <= 0:
                    tarra_ton = bruto_ton
                lengte_m = lengte_dm / 10.0
                
                wagons.append({
                    "Volgorde": volgorde,
                    "Kenteken": w_nr,
                    "Netto": netto_ton,
                    "Tarra": tarra_ton,
                    "Bruto": bruto_ton,
                    "Lengte": lengte_m,
                    "RemP": frein_t,
                    "RemHand": handrem_t,
                    "Type": "Wagon"
                })
                volgorde += 1
    except Exception as e:
        st.error(f"Fout bij verwerking Nieuwe Wagons PDF: {e}")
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
            headers[5]: w['Tarra'],
            headers[6]: w['Bruto'],
            headers[7]: w['Lengte'],
            headers[12]: w['RemP'],
            headers[10]: w['RemHand']
        }
        df_result = pd.concat([df_result, pd.DataFrame([row])], ignore_index=True)
        
    df_result = df_result.fillna("")
    return df_result
