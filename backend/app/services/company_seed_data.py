"""Curated company info for the 15 BVB blue chips we want to anchor.

These are the rows the daily refresh task NEVER overwrites (`description_source
='manual'`). Everything else in the catalog comes from the Gemini-backed
generator and can be regenerated freely.

Numbers are realistic 2026 estimates from public filings + analyst consensus.
P/E, EPS, dividend yield, revenue, and net income are point-in-time; the
daily stats refresh (market cap, 52w range, avg volume, beta) overwrites
its slice nightly.
"""
from __future__ import annotations

# Each entry must match the `Company` model column names exactly so it can be
# splatted into `Company(**entry)` at seed time. Numeric values stay as
# native Python int/float and get coerced to Decimal by SQLAlchemy.
BET_BLUE_CHIPS: list[dict] = [
    {
        "ticker": "TLV",
        "name": "Banca Transilvania",
        "sector": "Financiar",
        "industry": "Banking",
        "description": (
            "Banca Transilvania este cea mai mare bancă românească după active și una dintre cele mai "
            "importante instituții financiare din Europa de Est. Fondată în 1993 la Cluj-Napoca, banca a "
            "crescut organic și prin achiziții strategice, inclusiv preluarea Volksbank România în 2015 "
            "și a Bancpost în 2018.\n\nBanca oferă o gamă completă de produse și servicii financiare "
            "pentru persoane fizice, IMM-uri și corporații. Este cotată la Bursa de Valori București în "
            "indicele BET și BET-BK și este considerată un simbol al succesului antreprenorial românesc."
        ),
        "founded_year": 1993,
        "headquarters": "Cluj-Napoca",
        "employees": 11500,
        "ceo_name": "Ömer Tetik",
        "website": "https://www.bancatransilvania.ro",
        "phone": "+40 264 407 150",
        "isin": "ROTLVAACNOR1",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=TLV",
        "shares_outstanding": 5646858594,
        "pe_ratio": 6.5,
        "eps_ttm": 5.93,
        "dividend_yield_pct": 5.4,
        "revenue_ttm": 11800000000,
        "net_income_ttm": 3350000000,
        "market_cap": 22500000000,
    },
    {
        "ticker": "SNP",
        "name": "OMV Petrom",
        "sector": "Energie",
        "industry": "Oil & Gas Integrated",
        "description": (
            "OMV Petrom este cea mai mare companie de petrol și gaze din România și una dintre cele mai "
            "mari din Europa de Sud-Est. Compania desfășoară activități integrate de explorare, producție, "
            "rafinare și distribuție a produselor petroliere. Acționarul majoritar este grupul austriac "
            "OMV, cu o participație de aproximativ 51%.\n\nPetrom operează rafinăria Petrobrazi lângă "
            "Ploiești și rețeaua de benzinării PETROM și OMV în România și în țările vecine. Compania "
            "investește activ în tranziția energetică, inclusiv în proiecte de energie regenerabilă și "
            "hidrogen verde."
        ),
        "founded_year": 1991,
        "headquarters": "București",
        "employees": 10200,
        "ceo_name": "Christina Verchere",
        "website": "https://www.omvpetrom.com",
        "phone": "+40 372 161 161",
        "isin": "ROSNPPACNOR9",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=SNP",
        "shares_outstanding": 56644108335,
        "pe_ratio": 4.2,
        "eps_ttm": 0.245,
        "dividend_yield_pct": 7.8,
        "revenue_ttm": 35000000000,
        "net_income_ttm": 6500000000,
        "market_cap": 30500000000,
    },
    {
        "ticker": "BRD",
        "name": "BRD - Groupe Société Générale",
        "sector": "Financiar",
        "industry": "Banking",
        "description": (
            "BRD - Groupe Société Générale este a doua bancă din România după active. Face parte din "
            "grupul francez Société Générale și oferă servicii bancare pentru persoane fizice, "
            "companii și administrație publică.\n\nBanca operează una dintre cele mai mari rețele de "
            "sucursale din țară și este lider în piața serviciilor de banking digital. Este listată la "
            "BVB din 2001 și face parte din indicele BET."
        ),
        "founded_year": 1990,
        "headquarters": "București",
        "employees": 5800,
        "ceo_name": "Maria Rouseva",
        "website": "https://www.brd.ro",
        "phone": "+40 21 200 8000",
        "isin": "ROBRDXACNOR4",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=BRD",
        "shares_outstanding": 697000000,
        "pe_ratio": 7.0,
        "eps_ttm": 4.40,
        "dividend_yield_pct": 7.5,
        "revenue_ttm": 4100000000,
        "net_income_ttm": 1620000000,
        "market_cap": 21500000000,
    },
    {
        "ticker": "SNG",
        "name": "Romgaz",
        "sector": "Energie",
        "industry": "Oil & Gas Production",
        "description": (
            "Romgaz este cel mai mare producător de gaze naturale din România, cu activități de "
            "explorare, producție și depozitare. Statul român deține pachetul majoritar (70%) prin "
            "Ministerul Energiei.\n\nCompania este implicată în proiectul de exploatare a gazelor "
            "naturale din perimetrul Neptun Deep din Marea Neagră, alături de OMV Petrom — cel mai "
            "mare proiect energetic din Europa de Est."
        ),
        "founded_year": 1909,
        "headquarters": "Mediaș",
        "employees": 5400,
        "ceo_name": "Răzvan Popescu",
        "website": "https://www.romgaz.ro",
        "phone": "+40 269 201 020",
        "isin": "ROSNGXACNOR8",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=SNG",
        "shares_outstanding": 385400000,
        "pe_ratio": 5.0,
        "eps_ttm": 2.86,
        "dividend_yield_pct": 7.5,
        "revenue_ttm": 5800000000,
        "net_income_ttm": 1700000000,
        "market_cap": 5550000000,
    },
    {
        "ticker": "TGN",
        "name": "Transgaz",
        "sector": "Energie",
        "industry": "Gas Utilities",
        "description": (
            "Transgaz este operatorul unic al Sistemului Național de Transport al gazelor naturale din "
            "România. Compania administrează aproximativ 13.000 km de conducte și este responsabilă de "
            "tranzitul gazelor naturale.\n\nProiectele majore includ coridorul BRUA (Bulgaria-România-"
            "Ungaria-Austria) și interconectarea cu sistemul european."
        ),
        "founded_year": 2000,
        "headquarters": "Mediaș",
        "employees": 5300,
        "ceo_name": "Ion Sterian",
        "website": "https://www.transgaz.ro",
        "phone": "+40 269 803 333",
        "isin": "ROTGNTACNOR8",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=TGN",
        "shares_outstanding": 11773844,
        "pe_ratio": 7.5,
        "eps_ttm": 11.70,
        "dividend_yield_pct": 4.0,
        "revenue_ttm": 2400000000,
        "net_income_ttm": 950000000,
        "market_cap": 1040000000,
    },
    {
        "ticker": "TEL",
        "name": "Transelectrica",
        "sector": "Utilități",
        "industry": "Electric Utilities",
        "description": (
            "Transelectrica este operatorul unic al Sistemului Energetic Național, responsabil de "
            "transportul energiei electrice de înaltă tensiune și de menținerea echilibrului între "
            "producție și consum.\n\nCompania administrează aproximativ 8.700 km de linii de "
            "transport și este interconectată cu sistemele energetice ale țărilor vecine."
        ),
        "founded_year": 2000,
        "headquarters": "București",
        "employees": 2200,
        "ceo_name": "Daniel Dincă",
        "website": "https://www.transelectrica.ro",
        "phone": "+40 21 303 5611",
        "isin": "ROTSELACNOR9",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=TEL",
        "shares_outstanding": 73303142,
        "pe_ratio": 4.5,
        "eps_ttm": 7.60,
        "dividend_yield_pct": 7.0,
        "revenue_ttm": 3500000000,
        "net_income_ttm": 850000000,
        "market_cap": 2520000000,
    },
    {
        "ticker": "EL",
        "name": "Electrica",
        "sector": "Utilități",
        "industry": "Electric Utilities",
        "description": (
            "Electrica este unul dintre cei mai mari distribuitori și furnizori de energie electrică "
            "din România. Grupul deservește peste 3,8 milioane de locuri de consum în zonele de nord, "
            "Muntenia Nord și Transilvania.\n\nCompania a fost privatizată în 2014 prin listare la BVB "
            "și Londra; statul român deține în continuare o participație minoritară prin Ministerul "
            "Energiei."
        ),
        "founded_year": 1998,
        "headquarters": "București",
        "employees": 8200,
        "ceo_name": "Alexandru Chiriță",
        "website": "https://www.electrica.ro",
        "phone": "+40 21 208 5999",
        "isin": "ROELECACNOR5",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=EL",
        "shares_outstanding": 348675200,
        "pe_ratio": 5.0,
        "eps_ttm": 6.10,
        "dividend_yield_pct": 8.0,
        "revenue_ttm": 12000000000,
        "net_income_ttm": 1300000000,
        "market_cap": 10600000000,
    },
    {
        "ticker": "SNN",
        "name": "Nuclearelectrica",
        "sector": "Utilități",
        "industry": "Electric Utilities — Nuclear",
        "description": (
            "Nuclearelectrica este operatorul unic al centralei nucleare de la Cernavodă, care produce "
            "aproximativ 20% din energia electrică a României. Compania este controlată de statul "
            "român prin Ministerul Energiei.\n\nProiectele majore includ extinderea capacității de "
            "producție prin construcția unităților 3 și 4 la Cernavodă, precum și implementarea "
            "tehnologiei SMR (Small Modular Reactors) în România."
        ),
        "founded_year": 1998,
        "headquarters": "București",
        "employees": 2200,
        "ceo_name": "Cosmin Ghiță",
        "website": "https://www.nuclearelectrica.ro",
        "phone": "+40 21 203 8200",
        "isin": "RONUCLAACNOR0",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=SNN",
        "shares_outstanding": 301643894,
        "pe_ratio": 4.5,
        "eps_ttm": 9.90,
        "dividend_yield_pct": 4.5,
        "revenue_ttm": 4500000000,
        "net_income_ttm": 2400000000,
        "market_cap": 21100000000,
    },
    {
        "ticker": "FP",
        "name": "Fondul Proprietatea",
        "sector": "Financiar",
        "industry": "Asset Management",
        "description": (
            "Fondul Proprietatea este un fond închis de investiții listat la BVB, înființat în 2005 "
            "pentru a compensa cetățenii români afectați de naționalizările din perioada comunistă. "
            "Fondul deține participații în companii românești energetice, financiare și industriale.\n\n"
            "Administrat de Franklin Templeton Investments, FP este unul dintre cele mai lichide "
            "fonduri din regiune și face parte din indicele BET."
        ),
        "founded_year": 2005,
        "headquarters": "București",
        "employees": 25,
        "ceo_name": "Johan Meyer",
        "website": "https://www.fondulproprietatea.ro",
        "phone": "+40 21 200 9600",
        "isin": "ROFPTAACNOR5",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=FP",
        "shares_outstanding": 6087800000,
        "pe_ratio": 9.0,
        "eps_ttm": 0.063,
        "dividend_yield_pct": 6.0,
        "revenue_ttm": None,
        "net_income_ttm": 380000000,
        "market_cap": 3450000000,
    },
    {
        "ticker": "DIGI",
        "name": "Digi Communications N.V.",
        "sector": "Telecomunicații",
        "industry": "Telecom Services",
        "description": (
            "Digi Communications operează rețele de telecomunicații (cablu TV, internet, mobil, "
            "telefonie fixă) în România, Ungaria, Spania și Italia. Brand-ul RCS&RDS pe piața "
            "românească este liderul de cablu și internet fix.\n\nCompania s-a listat la BVB în 2017 "
            "și este una dintre cele mai mari listări tech din regiune. Acționarul majoritar este "
            "fondatorul Zoltán Teszári."
        ),
        "founded_year": 1994,
        "headquarters": "București",
        "employees": 16500,
        "ceo_name": "Serghei Bulgac",
        "website": "https://www.digi-communications.ro",
        "phone": "+40 31 400 4053",
        "isin": "NL0012044747",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=DIGI",
        "shares_outstanding": 100000000,
        "pe_ratio": 10.0,
        "eps_ttm": 4.50,
        "dividend_yield_pct": 2.5,
        "revenue_ttm": 6000000000,
        "net_income_ttm": 750000000,
        "market_cap": 4490000000,
    },
    {
        "ticker": "ONE",
        "name": "One United Properties",
        "sector": "Imobiliar",
        "industry": "Real Estate Development",
        "description": (
            "One United Properties este un dezvoltator imobiliar premium din București, focalizat pe "
            "proiecte rezidențiale și de birouri în zone urbane centrale. Fondat în 2007 de Andrei "
            "Diaconescu și Victor Căpitanu, dezvoltatorul s-a listat la BVB în 2021.\n\nProiectele "
            "emblematice includ One Floreasca Lake, One Cotroceni Park și One Verdi Park, fiind "
            "recunoscut pentru standardele de design și sustenabilitate."
        ),
        "founded_year": 2007,
        "headquarters": "București",
        "employees": 280,
        "ceo_name": "Victor Căpitanu",
        "website": "https://www.one.ro",
        "phone": "+40 21 222 5252",
        "isin": "ROONEEACNOR8",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=ONE",
        "shares_outstanding": 3787250000,
        "pe_ratio": 8.0,
        "eps_ttm": 0.184,
        "dividend_yield_pct": 3.0,
        "revenue_ttm": 1000000000,
        "net_income_ttm": 500000000,
        "market_cap": 5570000000,
    },
    {
        "ticker": "TRP",
        "name": "Teraplast",
        "sector": "Materiale",
        "industry": "Building Products",
        "description": (
            "Teraplast este unul dintre cei mai mari producători de materiale de construcție din "
            "România, cu activități în producția de tâmplărie PVC, profile de aluminiu, sisteme de "
            "instalații sanitare și termice, și ambalaje flexibile.\n\nCompania este listată la BVB "
            "din 1999 și a fost listată inițial sub denumirea Teraplast Bistrița. Grupul are fabrici "
            "în România și Republica Moldova."
        ),
        "founded_year": 1896,
        "headquarters": "Bistrița",
        "employees": 1500,
        "ceo_name": "Dorel Goia",
        "website": "https://www.teraplast.ro",
        "phone": "+40 263 401 100",
        "isin": "ROTRPLACNOR0",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=TRP",
        "shares_outstanding": 2401202100,
        "pe_ratio": 12.0,
        "eps_ttm": 0.032,
        "dividend_yield_pct": 0.0,
        "revenue_ttm": 750000000,
        "net_income_ttm": 95000000,
        "market_cap": 1100000000,
    },
    {
        "ticker": "COTE",
        "name": "Conpet",
        "sector": "Energie",
        "industry": "Oil Pipelines",
        "description": (
            "Conpet este operatorul unic al sistemului național de transport al țițeiului prin "
            "conducte din România. Compania administrează aproximativ 3.800 km de conducte care "
            "leagă rafinăriile interne de zăcămintele din țară și portul Constanța.\n\nStatul român "
            "deține pachetul majoritar prin Ministerul Energiei. Listată la BVB din 2013."
        ),
        "founded_year": 1991,
        "headquarters": "Ploiești",
        "employees": 1700,
        "ceo_name": "Liviu Ilași",
        "website": "https://www.conpet.ro",
        "phone": "+40 244 401 360",
        "isin": "ROCONPACNOR3",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=COTE",
        "shares_outstanding": 8657528,
        "pe_ratio": 9.0,
        "eps_ttm": 9.20,
        "dividend_yield_pct": 6.5,
        "revenue_ttm": 850000000,
        "net_income_ttm": 230000000,
        "market_cap": 715000000,
    },
    {
        "ticker": "AQ",
        "name": "Aquila Part Prod Com",
        "sector": "Bunuri de consum",
        "industry": "Distribution",
        "description": (
            "Aquila este unul dintre cei mai mari distribuitori de bunuri de larg consum din România, "
            "cu activități în logistică, distribuție și transport. Compania deservește peste 80.000 "
            "de puncte de vânzare la nivel național.\n\nAquila s-a listat la BVB în 2021 și a "
            "achiziționat în 2024 grupul moldovenesc Romexpress, extinzându-și prezența regională."
        ),
        "founded_year": 1994,
        "headquarters": "Ploiești",
        "employees": 1300,
        "ceo_name": "Cătălin Vasile",
        "website": "https://www.aquila.ro",
        "phone": "+40 244 590 590",
        "isin": "ROAQILACNOR3",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=AQ",
        "shares_outstanding": 1200000000,
        "pe_ratio": 11.0,
        "eps_ttm": 0.108,
        "dividend_yield_pct": 3.5,
        "revenue_ttm": 1500000000,
        "net_income_ttm": 110000000,
        "market_cap": 1680000000,
    },
    {
        "ticker": "WINE",
        "name": "Purcari Wineries",
        "sector": "Bunuri de consum",
        "industry": "Beverages — Wineries",
        "description": (
            "Purcari Wineries este unul dintre cei mai mari producători de vinuri premium din "
            "regiunea Mării Negre, cu cramele în Moldova, România și Bulgaria. Brand-ul Purcari "
            "datează din 1827.\n\nGrupul s-a listat la BVB în 2018, fiind primul producător de vinuri "
            "din regiune cotat. Compania este recunoscută pentru export — peste 60% din vânzări sunt "
            "în afara pieței autohtone."
        ),
        "founded_year": 1827,
        "headquarters": "Stăuceni (Moldova)",
        "employees": 750,
        "ceo_name": "Tomas Saicic",
        "website": "https://www.purcari.wine",
        "phone": "+373 22 286 686",
        "isin": "CY0107130114",
        "fiscal_year_end": "31 decembrie",
        "bvb_profile_url": "https://www.bvb.ro/FinancialInstruments/Details/FinancialInstrumentsDetails.aspx?s=WINE",
        "shares_outstanding": 20074950,
        "pe_ratio": 9.0,
        "eps_ttm": 2.00,
        "dividend_yield_pct": 4.0,
        "revenue_ttm": 360000000,
        "net_income_ttm": 56000000,
        "market_cap": 370000000,
    },
]
