#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Text as it is sent on the CW bands, made from templates: contest runs, short activator contacts, rag chews, bulletins,
beacons, and the odd call or question between them. One line is one over. tools/lnggen.py learns the joint decoder's language
model from it.

  tools/cwtext.py [--seed N] [--lines N]        prints the text

Nothing here is taken from the recordings or the synthetic sets the decoder is measured on (tools/versus_sets.py)."""
import random
import sys


def entries(text):
    """the words of a text; an underscore stands for the space inside an entry"""
    return [w.replace("_", " ") for w in text.split()]


# prefixes and roughly how often one hears them
PREFIX = {
    "K": 60, "W": 50, "N": 45, "AA": 9, "AB": 8, "AC": 8, "AD": 8, "AE": 6, "AF": 4, "AG": 4, "AI": 4, "AJ": 2, "AK": 2, "AL": 2,
    "KA": 7, "KB": 8, "KC": 8, "KD": 8, "KE": 7, "KF": 5, "KG": 5, "KI": 4, "KJ": 3, "KK": 3, "KL": 2, "KM": 2, "KN": 2, "KO": 2,
    "KR": 2, "KS": 2, "KT": 2, "KU": 2, "KV": 1, "KW": 1, "KX": 1, "KY": 2, "KZ": 1, "NA": 2, "NB": 1, "NC": 1, "ND": 2, "NE": 2,
    "NF": 1, "NG": 1, "NI": 1, "NJ": 1, "NK": 1, "NM": 1, "NN": 2, "NO": 1, "NQ": 1, "NR": 1, "NS": 1, "NT": 1, "NU": 1, "NW": 1,
    "NX": 1, "NY": 1, "WA": 9, "WB": 9, "WC": 1, "WD": 3, "WE": 1, "WF": 1, "WG": 1, "WI": 1, "WJ": 1, "WK": 1, "WM": 1, "WN": 1,
    "WO": 1, "WQ": 1, "WR": 1, "WS": 1, "WT": 1, "WU": 1, "WV": 1, "WW": 1, "WX": 1, "WY": 1, "VE": 14, "VA": 6, "VY": 1, "VO": 1,
    "G": 12, "M": 7, "2E": 1, "GM": 3, "GW": 2, "GI": 1, "GD": 1, "GU": 1, "GJ": 1, "MM": 2, "MW": 1, "EI": 2, "DL": 26, "DJ": 8,
    "DK": 9, "DF": 5, "DG": 2, "DH": 2, "DM": 4, "DO": 1, "DB": 1, "DC": 1, "DD": 1, "DR": 1, "F": 14, "TM": 1, "ON": 7, "OO": 1,
    "OT": 1, "PA": 9, "PD": 1, "PE": 1, "PG": 1, "PH": 1, "OZ": 5, "5P": 1, "SM": 7, "SA": 1, "SK": 1, "SE": 1, "LA": 4, "LB": 1,
    "OH": 7, "OG": 1, "ES": 3, "YL": 2, "LY": 5, "SP": 12, "SQ": 3, "SN": 1, "3Z": 1, "OK": 9, "OL": 2, "OM": 4, "OE": 5, "HB9": 6,
    "HA": 6, "HG": 1, "YO": 7, "YR": 1, "LZ": 6, "S5": 6, "S": 1, "9A": 6, "E7": 3, "YU": 5, "YT": 3, "Z3": 1, "I": 5, "IK": 6, "IZ": 6,
    "IV3": 1, "IW": 2, "IU": 2, "IT9": 2, "IS0": 1, "IN3": 1, "EA": 11, "EB": 1, "EC": 1, "EE": 1, "CT": 3, "CR": 1, "CS": 1, "UA": 9,
    "R": 6, "RA": 6, "RK": 1, "RL": 1, "RM": 1, "RN": 2, "RT": 1, "RU": 3, "RV": 2, "RW": 3, "RX": 2, "RZ": 2, "UB": 1, "UR": 7,
    "US": 3, "UT": 6, "UX": 2, "UW": 1, "UY": 1, "UZ": 1, "EW": 2, "EU": 1, "EV": 1, "ER": 1, "UN": 3, "4X": 2, "4Z": 1, "5B": 1,
    "SV": 3, "SX": 1, "TA": 2, "A6": 1, "A7": 1, "HZ": 1, "JA": 24, "JE": 4, "JF": 4, "JG": 2, "JH": 7, "JI": 3, "JJ": 2, "JK": 2,
    "JL": 2, "JM": 2, "JN": 2, "JO": 2, "JP": 1, "JQ": 1, "JR": 5, "JS": 1, "7K": 1, "7L": 1, "7N": 1, "8J": 1, "BG": 4, "BD": 2,
    "BH": 2, "BY": 1, "BA": 1, "BI": 1, "BV": 1, "VR": 1, "HL": 3, "DS": 1, "VU": 3, "HS": 2, "E2": 1, "YB": 3, "YC": 2, "YD": 1,
    "9M": 1, "9V": 1, "DU": 1, "VK": 8, "ZL": 4, "ZM": 1, "FK": 1, "KH6": 2, "KH7": 1, "KH0": 1, "KH2": 1, "KL7": 2, "ZS": 2, "CN": 1,
    "EA8": 3, "EA9": 1, "EA6": 1, "CT3": 1, "CT9": 1, "CU": 1, "D4": 1, "5H": 1, "5Z": 1, "9J": 1, "FR": 1, "3B8": 1, "PY": 9, "PP": 2,
    "PT": 2, "PU": 1, "PR": 1, "ZX": 1, "ZW": 1, "LU": 7, "LW": 1, "CE": 2, "CA": 1, "CX": 2, "HK": 2, "YV": 2, "HC": 1, "OA": 1,
    "XE": 3, "CO": 2, "CM": 1, "TI": 1, "HP": 1, "YN": 1, "TG": 1, "HI": 1, "KP4": 2, "KP2": 1, "WP4": 1, "NP4": 1, "NP2": 1, "V4": 1,
    "V3": 1, "PJ2": 1, "PJ4": 1, "P4": 1, "PZ": 1, "8P": 1, "J3": 1, "J6": 1, "ZF": 1, "VP2E": 1, "VP5": 1, "VP9": 1, "C6": 1, "6Y": 1,
    "FG": 1, "FM": 1, "FY": 1, "TK": 1, "HV": 1, "T7": 1, "9H": 1, "ZB": 1, "OX": 1, "OY": 1, "TF": 1, "JW": 1, "JX": 1, "3V": 1,
    "SU": 1, "ZC4": 1, "OD": 1, "JY": 1, "9K": 1, "A4": 1, "EK": 1, "4L": 1, "4J": 1, "UK": 1, "EX": 1, "JT": 1, "S2": 1, "4S": 1,
    "XV": 1, "V6": 1, "V7": 1, "T8": 1, "3D2": 1, "5W": 1, "A3": 1, "ZK": 1, "FO": 1, "TX": 1, "CE0Y": 1, "3Y": 1, "VP8": 1}
NAMES = """AL ALAN ALBERT ALEX ALEXANDER ALFRED ALICE ANDERS ANDRE ANDREA ANDREAS ANDREI ANDREW ANDY ANN ANNA ANNE ANTHONY ANTON
ANTONIO ARNE ARNOLD ART ARTHUR ARTURO BARBARA BARRY BART BEN BENGT BERND BERNIE BERT BILL BJORN BO BOB BOBBY BORIS BRAD BRETT
BRIAN BRUCE BRUNO BUD BURT CAL CARL CARLO CARLOS CAROL CESAR CHARLES CHARLIE CHET CHRIS CHUCK CLAUDE CLAUS CLIFF CLINT COLIN CRAIG
CURT DALE DAN DANIEL DANNY DARRELL DAVE DAVID DEAN DEBBIE DENIS DENNIS DEREK DICK DIETER DIMITRI DMITRY DON DONALD DOUG DOUGLAS DREW
DUANE DUNCAN DUTCH EARL ED EDDIE EDGAR EDUARDO EDWARD ELLEN EMIL ERIC ERIK ERNIE ERNST ERWIN EUGENE EVA FELIX FERNANDO FRANCESCO
FRANCIS FRANCISCO FRANCO FRANK FRANZ FRED FRITZ GABRIEL GARY GENE GEOFF GEORG GEORGE GERALD GERARD GERD GERRY GIANNI GIL GINO
GIORGIO GIOVANNI GIUSEPPE GLEN GLENN GORDON GRAHAM GREG GUENTER GUIDO GUS GUY HAL HANK HANS HARALD HARRY HARVEY HEINZ HELMUT HENK
HENRY HERB HERBERT HERMAN HIRO HIROSHI HOWARD HUGH IAN IGOR INGO IRINA IVAN IVO JACK JACQUES JAKE JAKOB JAMES JAN JANE JANUSZ JASON
JAY JEAN JEFF JEFFREY JENS JERRY JESSE JIM JIMMY JIRI JOACHIM JOAO JOE JOEL JOERG JOHAN JOHANN JOHN JOHNNY JON JORGE JOSE JOSEF
JOSEPH JOSH JUAN JUERGEN JUHA JULIAN JURI KAI KARL KATHY KAZ KEITH KEN KENNETH KENT KEVIN KIM KIRK KJELL KLAUS KURT LARRY LARS LAURI
LEE LEN LEO LEON LEONARD LES LINDA LLOYD LOU LOUIS LUC LUCA LUIGI LUIS LUTZ MAC MANFRED MANUEL MARC MARCO MARCUS MARIA MARIO MARK
MARTIN MARTY MARY MASA MATS MATT MAURICE MAX MEL MICHAEL MICHEL MIGUEL MIKE MIKHAIL MIKKO MILAN MIRO MITCH MORRIS MURRAY NEAL NEIL
NELSON NICK NICO NICOLA NIELS NIGEL NIKOLAI NILS NORBERT NORM NORMAN OLAF OLE OLEG OLLI OSCAR OTTO PABLO PACO PAT PATRICK PAUL PAVEL
PAWEL PEDRO PEKKA PER PERCY PETE PETER PETR PETRI PHIL PHILIP PIERO PIERRE PIET PIOTR RAINER RALF RALPH RAMON RANDY RAUL RAY RAYMOND
REINER REINHARD RENE RICARDO RICH RICHARD RICK ROB ROBBIE ROBERT ROBERTO ROD ROGER ROLAND ROLF ROMAN RON RONALD ROSS ROY RUDI RUDY
RUSS RUTH SAM SAMUEL SANDY SCOTT SEAN SEPPO SERGE SERGEI SERGEY SERGIO SHANE SID SIEGFRIED SIMON SLAVA STAN STEFAN STEFANO STEPHEN
STEVE STEVEN STEW STU STUART SUE SVEN TAD TAKA TAKASHI TAPIO TED TERJE TERRY THEO THOMAS TIM TIMO TINA TODD TOM TOMAS TOMMY TONY
TORE TORSTEN TRAVIS TREVOR UDO ULF ULI ULRICH UWE VAL VALERY VASILY VERN VIC VICTOR VINCE VIRGIL VITO VLAD VLADIMIR WALLY WALT WALTER
WARREN WAYNE WERNER WES WILFRIED WILL WILLI WILLIAM WILLY WOLF WOLFGANG YOSHI YURI YVES ZBIGNIEW ZORAN""".split()
CITIES = entries("""ATLANTA AUSTIN BALTIMORE BOSTON BUFFALO CHARLOTTE CHICAGO CINCINNATI CLEVELAND COLUMBUS DALLAS DAYTON DENVER DETROIT EL_PASO FRESNO
HOUSTON HUNTSVILLE INDIANAPOLIS JACKSONVILLE KANSAS_CITY KNOXVILLE LAS_VEGAS LITTLE_ROCK LOS_ANGELES LOUISVILLE MADISON MEMPHIS
MIAMI MILWAUKEE MINNEAPOLIS NASHVILLE NEW_ORLEANS NEW_YORK NEWARK NORFOLK OAKLAND OKLAHOMA_CITY ORLANDO PEORIA PHILADELPHIA PHOENIX
PITTSBURGH PORTLAND PROVIDENCE RALEIGH RICHMOND ROCHESTER SACRAMENTO SALEM SALT_LAKE_CITY SAN_ANTONIO SAN_DIEGO SAN_FRANCISCO
SAN_JOSE SAVANNAH SEATTLE SPOKANE SPRINGFIELD ST_LOUIS SYRACUSE TOLEDO TUCSON VIRGINIA_BEACH WICHITA CALGARY EDMONTON HALIFAX
HAMILTON LONDON MONTREAL OTTAWA QUEBEC REGINA SASKATOON TORONTO VANCOUVER VICTORIA WINNIPEG AMSTERDAM ANTWERP ATHENS BARCELONA BARI
BASEL BELGRADE BERLIN BERN BILBAO BIRMINGHAM BOLOGNA BONN BORDEAUX BRATISLAVA BREST BRISTOL BRNO BRUSSELS BUCHAREST BUDAPEST
CAMBRIDGE CLUJ COLOGNE COPENHAGEN CORK DEBRECEN DORTMUND DRESDEN DUBLIN DUESSELDORF EDINBURGH ESSEN FLORENCE FRANKFURT GENEVA GENOA
GLASGOW GOTHENBURG GRONINGEN HAMBURG HANNOVER HELSINKI INNSBRUCK KAUNAS KIEL KIEV KRAKOW LEEDS LEIPZIG LILLE LINZ LISBON LIVERPOOL
LJUBLJANA LODZ LUBLIN LVIV LYON MADRID MAGDEBURG MANCHESTER MARIBOR MARSEILLE MILANO MINSK MOSCOW MUNICH NAPOLI NICE NOVI_SAD
NUERNBERG ODESSA OSLO OSTRAVA PADOVA PALERMO PARIS PLOVDIV POZNAN PRAGUE RIGA ROMA ROSTOCK ROTTERDAM SALZBURG SARAJEVO SEVILLA
SKOPJE SOFIA SPLIT STOCKHOLM STUTTGART TALLINN TAMPERE TARTU TORINO TOULOUSE TRONDHEIM UTRECHT VALENCIA VARNA VENEZIA VERONA VIENNA
VILNIUS WARSAW WROCLAW ZAGREB ZURICH ANKARA ISTANBUL HAIFA TEL_AVIV DUBAI DELHI MUMBAI BANGKOK BEIJING SHANGHAI HONG_KONG TAIPEI
SEOUL TOKYO OSAKA NAGOYA SAPPORO YOKOHAMA KYOTO HIROSHIMA FUKUOKA MANILA JAKARTA SINGAPORE ADELAIDE BRISBANE CANBERRA HOBART
MELBOURNE PERTH SYDNEY AUCKLAND CHRISTCHURCH WELLINGTON CAPE_TOWN DURBAN JOHANNESBURG CAIRO NAIROBI BOGOTA BRASILIA BUENOS_AIRES
CARACAS CORDOBA CURITIBA HAVANA LIMA MEXICO_CITY MONTEVIDEO PORTO_ALEGRE RECIFE RIO_DE_JANEIRO ROSARIO SAN_JUAN SANTIAGO SAO_PAULO""")
STATES = """AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN
TX UT VT VA WA WV WI WY ON QC BC AB SK MB NS NB PEI NL""".split()
STATE_NAMES = """ALABAMA ALASKA ARIZONA ARKANSAS CALIFORNIA COLORADO CONNECTICUT DELAWARE FLORIDA GEORGIA HAWAII IDAHO ILLINOIS INDIANA
IOWA KANSAS KENTUCKY LOUISIANA MAINE MARYLAND MASS MICHIGAN MINNESOTA MISSISSIPPI MISSOURI MONTANA NEBRASKA NEVADA OHIO OKLAHOMA OREGON
PENNA TENNESSEE TEXAS UTAH VERMONT VIRGINIA WASHINGTON WISCONSIN WYOMING ONTARIO QUEBEC ALBERTA""".split()
SECTIONS = """CT EMA ME NH RI VT WMA ENY NLI NNJ NNY SNJ WNY DE EPA MDC WPA AL GA KY NC NFL SC SFL WCF TN VA PR VI AR LA MS NM NTX OK STX WTX
EB LAX ORG SB SCV SDG SF SJV SV PAC AZ EWA ID MT NV OR UT WWA WY AK MI OH WV IL IN WI CO IA KS MN MO NE ND SD MAR NL QC ONE ONN ONS GTA MB
SK AB BC NT""".split()
RIGS = entries("""IC7300 IC7610 IC705 IC718 IC7100 IC706 IC735 IC756 IC7600 IC7851 IC9700 FT991 FT991A FT891 FT817 FT818 FT857 FT897 FT450 FT710
FT1000 FT2000 FT5000 FTDX10 FTDX101 FTDX3000 FTDX1200 K1 K2 K3 K3S K4 KX1 KX2 KX3 TS590 TS590SG TS890 TS990 TS480 TS520 TS530 TS570
TS830 TS850 TS930 TS940 TS950 TS2000 FLEX FLEX_6400 FLEX_6600 QCX QCX_MINI QMX QDX MTR TRUSDX ARGONAUT OMNI ORION EAGLE HW8 HW9
HW101 SB101 DX60 DRAKE TR4 TR7 C_LINE KWM2 COLLINS XIEGU G90 X6100 X5105 X6200 FT101 FT7 ELECRAFT_K3 HOMEBREW HB KENWOOD YAESU ICOM
TEN_TEC SUNSDR ANAN HERMES""")
ANTS = entries("""DIPOLE G5RV EFHW VERT VERTICAL YAGI 3_EL_YAGI 4_EL_YAGI 2_EL_QUAD BEAM LOOP WIRE LW LONG_WIRE INV_V INVERTED_V INV_L WINDOM HEXBEAM
HEX_BEAM QUAD GP DELTA_LOOP END_FED END_FED_WIRE RANDOM_WIRE OCF_DIPOLE DOUBLET ZEPP SPIDERBEAM MAG_LOOP WHIP BUTTERNUT CUSHCRAFT_R7
HUSTLER TRIBANDER STEPPIR 80M_LOOP 40M_DIPOLE 20M_DIPOLE FAN_DIPOLE TRAP_DIPOLE LPDA""")
WX = entries("""SUNNY CLOUDY CLDY RAIN RAINING SNOW SNOWING WINDY FOGGY HOT COLD WARM COOL NICE FB FINE OVC OVERCAST CLR CLEAR DRY WET HUMID STORMY
PARTLY_CLOUDY LIGHT_RAIN HEAVY_RAIN BLUE_SKY THUNDERSTORM""")
JOBS = entries("""RETIRED_ENGINEER TEACHER RETIRED_TEACHER RETIRED_ENGINEER ELECTRICIAN DOCTOR NURSE PILOT FARMER DRIVER STUDENT PROGRAMMER SAILOR
RETIRED_NAVY TECHNICIAN MECHANIC LAWYER POLICEMAN CARPENTER""")
GREET = "GM GA GE GD GN HI HELLO TNX TKS".split()
PHRASES = """TNX FER CALL|TNX FER THE CALL|TNX CALL|TNX FER QSO|TKS FER QSO|TNX QSO|MNI TNX|MNI TNX FER QSO|TNX FER NICE QSO|TNX FER FB QSO
TNX FER RPRT|TNX RPT|TNX FER INFO|TNX FER THE REPORT|SOLID CPY|SOLID COPY|SOLID HR|ALL OK|ALL CPY|R ALL|R R|FB|VY FB|FB OM|FB CPY
FB ON UR RIG|FB ON THE RIG|FB ON ALL|UR SIG FB|UR SIGS FB|UR VY STRONG|FB SIG HR|FB SIGNAL|NICE SIGNAL|NICE FIST|NICE KEYING|NICE TO MEET U
GLAD TO MEET U|GOOD TO HEAR U|GOOD TO WORK YOU|NICE TO WORK YOU AGN|HPE CU AGN|HPE CUAGN|HOPE CU AGN SOON|HPE CU AGN SN|CU AGN|CUL|CU LATER
CU ON THE BANDS|GL|GL ES 73|GL ES GUD DX|GL ES DX|GUD DX|BEST DX|BEST 73|VY 73|73 ES GL|73 ES TNX|73 ES HPE CU AGN|73 TU|73 TO U|73 OM
73 ES GOD BLESS|GOD BLESS|BCNU|GB|GN|HAVE A NICE DAY|HAVE A GOOD DAY|HAVE A GOOD WEEKEND|HAVE A NICE EVENING|HAPPY NEW YEAR|HNY|MERRY XMAS
SRI|SRI OM|SRI QRM|SRI QSB|SRI QRN HR|QRM HR|QRN HR|QSB HR|QSB ON UR SIG|BAD QSB|HVY QRN|QRM ON FREQ|QSB BUT OK|BAND IS OPEN|BAND IS NOISY
BAND IS DEAD|BAND FADING|BAND CONDX POOR|CONDX GOOD|CONDX FAIR|CONDX NOT SO GOOD|UR 599 HR|UR 579 WITH QSB|UR 559 QSB|MISSED UR NAME
PSE RPT NAME|PSE RPT QTH|PSE RPT UR CALL|PSE AGN|PSE QRS|QRS PSE|PSE QSL|PSE QSL VIA BURO|QSL VIA BURO|QSL VIA LOTW|QSL VIA EQSL|QSL VIA QRZ
QSL SURE|QSL OK|QSL DIRECT|QSL 100 PCT|LOTW OK|QRZ COM OK|WILL QSL|MUST QRT|MUST QRT NW|GOING QRT|QRT NOW|QRT FER DINNER|DINNER IS READY
XYL CALLING|WILL QSY|QSY UP 1|QSY 7030|PSE QSY|HW CPY|HW CPY?|HW?|HW COPY OM|HW NW|HOW COPY|SO HW CPY?|SO HW?|OK?|BACK TO U|BK TO U|ALL FER NW
THATS ALL FER NW|THATS IT FROM HERE|WL LET U GO|WONT HOLD U|FIRST QSO|FIRST CW QSO|MY FIRST QSO WITH U|NEW TO CW|LEARNING CW|WORKING ON MY CW
USING STRAIGHT KEY|USING A BUG|USING PADDLE|USING VIBROPLEX|USING BENCHER PADDLES|KEY IS A J38|KEYER IS K1EL|ON BATTERY|ON SOLAR POWER
RUNNING QRP|RUNNING 5 WATTS|QRP 5W|PWR IS 100 W|PWR 100 W|ABT 100 WATTS|HW IS WX|WX HR IS|WX IS|TEMP IS|RIG HR IS|RIG IS|ANT IS|QTH IS
NAME IS|NAME HR IS|OP IS|OP HR|MY NAME IS|MY QTH IS|AGE IS|AGE HR IS|HAM SINCE|LICENSED SINCE|FIRST LICENSED IN|BEEN A HAM SINCE|BEEN HAM FER
WORKED ALL STATES|LOOKING FOR DX|LOOKING FER NEW ONES|CHASING PARKS|IN THE PARK|PORTABLE HR|MOBILE HR|ON THE BEACH|CAMPING HR|ON VACATION""".replace("\n", "|").split("|")
QUESTIONS = "? AGN AGN? CL? CALL? NR? NR NR? PSE AGN QRZ? QRZ QRL? QRL IE QSO B4 WKD B4 DUPE B4 QSL? UR CALL? STATE? NAME? EXCH? K? BK? R? K".split()
QCODES = "QRG QRL QRM QRN QRO QRP QRQ QRS QRT QRU QRV QRX QRZ QSB QSK QSL QSO QSP QST QSX QSY QTC QTH QTR".split()


def call(r, plain=False):
    c = r.choices(list(PREFIX), weights=list(PREFIX.values()))[0]
    if not c[-1].isdigit() or c in ("S5", "E7", "Z3", "A6", "A7", "D4", "V4", "V3", "P4", "J3", "J6", "C6", "T7", "A4", "S2", "V6", "V7", "T8", "A3", "E2"):
        c += str(r.randint(0, 9))
    c += "".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(r.choice((1, 2, 2, 2, 3, 3, 3))))
    if not plain:
        if r.random() < 0.05:
            c += "/" + r.choice(("P", "P", "P", "M", "QRP", "MM", "AM", "B", *"0123456789"))
        if r.random() < 0.03:
            c = r.choice(("DL", "F", "EA", "I", "W", "K", "VE3", "G", "EA8", "KH6", "VP9", "ZF2", "TF", "OE", "9A", "SV8", "LX", "3A", "HB0", "CT3", "PJ4", "FM")) + "/" + c
    return c


def rst(r):
    return r.choices(("599", "5NN", "579", "589", "569", "559", "549", "449", "459", "339", "439", "57N", "59N", "55N", "4NN", "479", "469", "539", "229", "319"),
                     weights=(30, 30, 12, 8, 6, 14, 3, 4, 2, 5, 1, 3, 1, 3, 1, 1, 1, 1, 1, 1))[0]


def cut(r, s, p=0.35):
    """a number as contesters send it: T or O for a zero, A for a 1, N for a 9"""
    if r.random() < p:
        s = s.replace("0", r.choice("TTTO"))
    if r.random() < p * 0.35:
        s = s.replace("1", "A")
    if r.random() < p * 0.7:
        s = s.replace("9", "N")
    return s


def serial(r):
    n = int(min(3500, 1 + r.expovariate(1 / 350)))
    return cut(r, str(n) if r.random() < 0.6 else "%03d" % n)


def grid(r):
    return r.choice(("JO", "JN", "IO", "KO", "KN", "EM", "FN", "EN", "FM", "EL", "DM", "CM", "CN", "DN", "PM", "QM", "KP", "JP", "IN", "IM", "GG", "FF", "QF")) + \
        str(r.randint(0, 9)) + str(r.randint(0, 9)) + (r.choice("ABCDEFGHIJKLMNOPQRSTUVWX") + r.choice("ABCDEFGHIJKLMNOPQRSTUVWX") if r.random() < 0.2 else "")


def exchange(r):
    """what one contest exchange is made of besides the report; the same kind through one run"""
    kind = r.choices(("serial", "zone", "state", "power", "name", "namestate", "fd", "ss", "grid", "none", "age"),
                     weights=(24, 24, 9, 9, 7, 7, 4, 3, 5, 8, 2))[0]
    return {
        "serial": lambda: serial(r),
        "zone": lambda: cut(r, r.choice(("%02d", "%d")) % r.choice((3, 4, 5, 4, 5, 8, 11, 13, 14, 14, 15, 15, 16, 17, 20, 25, 28, 30, 33, r.randint(1, 40)))),
        "state": lambda: r.choice(STATES),
        "power": lambda: r.choice(("K", "KW", "100", "1TT", "ATT", "400", "4TT", "5TT", "500", "200", "5", "5W", "1KW", "50", "QRP", "10", "25")),
        "name": lambda: f"{r.choice(NAMES)} {r.randint(1, 4000)}",
        "namestate": lambda: f"{r.choice(NAMES)} {r.choice(STATES)}",
        "fd": lambda: f"{r.randint(1, 12)}{r.choice('AAAABCDEF')} {r.choice(SECTIONS)}",
        "ss": lambda: f"{r.randint(1, 900)} {r.choice('ABQMUS')} {call(r, True)} {r.randint(0, 99):02d} {r.choice(SECTIONS)}",
        "grid": lambda: grid(r),
        "none": lambda: "",
        "age": lambda: str(r.randint(14, 90))}[kind], kind


def contest(r):
    me = call(r, True)
    ex, kind = exchange(r)
    report = "" if kind in ("name", "namestate", "fd", "ss") and r.random() < 0.9 else r.choices(("5NN ", "599 ", "ENN ", "NN "), weights=(20, 5, 2, 0.3))[0]
    cq = r.choice(("CQ TEST", "TEST", "CQ", "CQ CQ TEST", "CQ WW", "CQ WPX", "CQ SS", "CQ FD", "CQ CWT", "CWT", "CQ SST", "CQ NA", "CQ DX", "CQ EU", "CQ HA",
                   "CQ UA", "CQ IARU", "CQ NAQP", "CQ QP", "CQ MST", "CQ SAC", "CQ EA"))
    tail = r.choice(("TEST", "", "", "CQ", "CWT", "QRZ?", "K", "UP", "FD", "SST"))
    out = []
    for _ in range(r.randint(2, 8)):
        k = r.random()
        if k < 0.3:
            out.append(f"{cq} {' '.join([me] * r.choice((1, 1, 2, 2)))} {tail}")
        her = call(r)
        x = ex() or r.choice(("", "", "TU"))
        if r.random() < 0.15:
            x = f"{x} {x}"
        out.append(f"{her} {report}{x}" if r.random() < 0.8 else f"{her} {her} {report}{x}")
        if r.random() < 0.5:                                   # the other station, on the same frequency
            out.append(r.choice((her, f"{her} {her}", f"DE {her}")))
            y = ex()
            out.append(r.choice((f"{report}{y}", f"TU {report}{y}", f"R {report}{y}", f"{report}{y} {y}", f"{report}{y} TU", f"TU {y}")))
        out.append(r.choice((f"TU {me} {tail}", f"TU {me}", "TU", f"R TU {me} {tail}", f"QSL TU {me}", f"{her} TU {me}", f"TU 73 {me}", "TU EE", f"TU {her} 5NN {ex()}",
                             f"TNX {me} {tail}", f"CFM TU {me}", f"R {me}", f"EE {me}", me)))
        if r.random() < 0.2:
            out.append(r.choice(QUESTIONS))
        if r.random() < 0.05:
            out.append(f"{r.choice(('NR', 'UR NR', 'NR?'))} {ex()}")
    return out


def activator(r):
    """parks, summits, DX: a report and little else"""
    a = call(r)
    prog = r.choice(("POTA", "POTA", "SOTA", "WWFF", "IOTA", "SKCC", "QRP", "FISTS", "NA", "DX", "OTA", "SES"))
    out = [r.choice((f"CQ {prog} DE {a} {a} K", f"CQ CQ {prog} DE {a} {a} {prog} K", f"CQ {prog} {a}", f"CQ CQ CQ DE {a} {a} {prog} K", f"CQ {prog} {a} {a} K"))]
    for _ in range(r.randint(1, 4)):
        b, st, mine, rs, rs2 = call(r), r.choice(STATES), r.choice(STATES), rst(r), rst(r)
        g = r.choice(GREET[:4])
        out += [r.choice((b, f"{b} {b}")),
                r.choice((f"{b} {g} UR {rs} {rs} {mine} {mine} BK", f"{b} {g} {rs} {mine} BK", f"{b} UR {rs} {rs} {mine} BK", f"{b} 5NN", f"{b} 5NN TU", f"{b} {g} UR {rs} IN {mine} BK",
                          f"{b} {g} TNX FER CALL UR {rs} {rs} BK")),
                r.choice((f"BK {g} UR {rs2} {rs2} {st} {st} BK", f"BK TU UR {rs2} {rs2} {st} {st} BK", f"BK R UR {rs2} {st} TU BK", f"TU {rs2} {st} BK", f"5NN {st} TU", "5NN TU", "R 5NN TU 73",
                          f"BK {g} TNX UR {rs2} {rs2} IN {st} {st} 73 BK")),
                r.choice((f"BK TU {g[:0]}73 DE {a} {prog} K", "BK TU 73 E E", f"R TU 73 {a}", f"TU {r.choice(NAMES)} 73 DE {a} K", f"BK R R TU {st} 73 E E", "TU 73 EE", f"TU UP {a}", f"TU {a} UP",
                          f"TU {a}", f"BK FB TNX QSO 73 73 DE {a} QRZ?", f"R R TNX {st} 73 73 DE {a}"))]
        if r.random() < 0.15:
            out.append(r.choice(QUESTIONS + ["P2P", "P2P P2P", f"REF {r.choice(('K', 'US'))}{r.randint(1, 9999)}", "UP 1", "UP 2", "UP", "AS", "EE", "E E", "TU EE", "72", "72 EE"]))
    return out


def city(r):
    return r.choice(CITIES if r.random() < 0.8 else STATE_NAMES)


def temp(r):
    return r.choice((f"{r.randint(-20, 38)}C".replace("-", "MINUS "), f"{r.randint(0, 100)}F", f"{r.randint(0, 38)} C", f"{r.randint(10, 100)} F", f"{r.randint(0, 95)} DEG",
                     f"PLUS {r.randint(1, 35)}", f"{r.randint(0, 95)} DEGREES"))


def chat(r):
    """one sentence of a rag chew"""
    return r.choice((
        lambda: r.choice(PHRASES),
        lambda: r.choice(PHRASES),
        lambda: f"RIG {r.choice(('', 'IS ', 'HR IS ', 'HERE IS '))}{r.choice(RIGS)} {r.choice(('', 'AT ', 'RUNNING ', 'PWR ', 'ES '))}{r.choice((5, 10, 20, 25, 50, 80, 90, 100, 100, 200, 400, 500, 600))}{r.choice(('W', ' W', ' WATTS'))}",
        lambda: f"ANT {r.choice(('', 'IS ', 'IS A ', 'HR IS '))}{r.choice(ANTS)} {r.choice(('', f'UP {r.randint(5, 80)} FT', f'UP {r.randint(4, 30)}M', f'AT {r.randint(4, 30)} M', f'{r.randint(10, 80)} FT UP'))}",
        lambda: f"RIG {r.choice(RIGS)} ES ANT {r.choice(ANTS)}",
        lambda: f"WX {r.choice(('', 'IS ', 'HR IS ', 'HERE IS '))}{r.choice(WX)} {r.choice(('', temp(r), 'ES ' + temp(r), 'TEMP ' + temp(r), 'AND ' + temp(r)))}",
        lambda: f"TEMP {r.choice(('', 'IS ', 'ABT '))}{temp(r)}",
        lambda: f"AGE {r.choice(('', 'IS ', 'HR ', 'HR IS '))}{r.randint(15, 95)} {r.choice(('', 'YRS', 'ES RETIRED', 'YEARS'))}",
        lambda: f"{r.choice(('HAM SINCE', 'LICENSED SINCE', 'BEEN A HAM SINCE', 'LICENSED IN', 'FIRST LICENSED IN', 'ON THE AIR SINCE'))} {r.randint(1950, 2026)}",
        lambda: f"BEEN {r.choice(('A HAM', 'LICENSED', 'HAM'))} {r.choice(('FER', 'FOR', 'ABT'))} {r.randint(1, 70)} {r.choice(('YRS', 'YEARS'))}",
        lambda: f"{r.choice(('IM', 'I AM', 'AM'))} {r.choice(('', 'A ', 'AN '))}{r.choice(JOBS)}",
        lambda: f"QTH {r.choice(('', 'IS ', 'HR IS ', 'NR ', 'IS NR ', 'NEAR '))}{city(r)}",
        lambda: f"{r.randint(5, 90)} {r.choice(('MILES', 'KM', 'MI'))} {r.choice(('NORTH', 'SOUTH', 'EAST', 'WEST', 'N', 'S', 'E', 'W', 'NW', 'SE'))} OF {city(r)}",
        lambda: f"LOC {grid(r)}",
        lambda: f"{r.choice(('WKD', 'WORKED', 'HEARD'))} {call(r)} {r.choice(('ON', 'YESTERDAY ON', 'TODAY ON', 'LAST NITE ON'))} {r.choice((160, 80, 40, 30, 20, 17, 15, 12, 10, 6))}{r.choice((' M', 'M', ' METERS'))}",
        lambda: f"{r.choice(('NOW ON', 'QSY TO', 'CU ON', 'LOOK FOR ME ON'))} {r.choice((1, 3, 7, 10, 14, 18, 21, 24, 28, 50))}.{r.randint(0, 99):03d}",
        lambda: f"{r.choice(QCODES)} {r.choice(('HR', 'IS BAD', 'NW', 'OM', 'AGN', '', 'TNX', 'PSE'))}",
        lambda: f"UR {r.choice(('SIG', 'SIGS', 'SIGNAL', 'RST', 'FIST', 'KEYING', 'TONE'))} {r.choice(('IS ', ''))}{r.choice(('FB', 'VY FB', 'GUD', 'GOOD', 'STRONG', 'WEAK', 'FADING', 'CLEAN', 'SOLID', '599', '579', 'NICE'))}"))()


def qso(r):
    a, b = call(r), call(r)
    n1, n2, q1, q2 = r.choice(NAMES), r.choice(NAMES), city(r), city(r)
    sep = r.choice((" = ", " = ", " ", " ", " . ", ", "))
    out = []
    cq = r.choice(("CQ CQ CQ", "CQ CQ", "CQ CQ CQ CQ", "CQ", "CQ DX", "CQ CQ DX", "CQ NA", "CQ EU"))
    end = r.choice(("K", "K", "PSE K", "KN", "AR", "AR K", "AR PSE K", "BK", ""))
    out.append(f"{cq} DE {' '.join([a] * r.choice((1, 2, 2, 2, 3, 3)))} {end}")
    if r.random() < 0.3:
        out.append(r.choice((f"QRL? DE {a}", "QRL?", "QRL? QRL?", "IS FREQ IN USE?")))
    out.append(f"{a} {a if r.random() < 0.3 else ''} DE {b} {b} {r.choice(('K', 'AR', 'KN', '', 'AR K', b))}")

    def over(me, you, name, yours, place, first):
        s = []
        g = r.choice(GREET)
        s.append(f"{r.choice((you + ' DE ' + me, 'R R ' + you + ' DE ' + me, 'R ' + you + ' DE ' + me, 'BK', 'R', 'R R'))} {g} {r.choice(('OM', 'DR OM', 'DR ' + yours, yours, 'OM ' + yours, 'FRIEND', '', 'ES'))}")
        if first:
            rs = rst(r)
            s.append(r.choice(PHRASES[:8]))
            s.append(r.choice((f"UR RST {rs} {rs}", f"UR RST IS {rs} {rs}", f"UR {rs} {rs}", f"RST {rs} {rs}", f"UR RST {rs}", f"UR {rs} {rs} {rs}", f"RST IS {rs}")))
            s.append(r.choice((f"NAME {name} {name}", f"NAME IS {name} {name}", f"OP {name} {name}", f"NAME HR IS {name} {name}", f"NAME {name}", f"MY NAME IS {name} {name}", f"OP IS {name}")))
            s.append(r.choice((f"QTH {place} {place}", f"QTH IS {place} {place}", f"QTH NR {place}", f"QTH {place}", f"QTH HR IS {place}", f"MY QTH IS {place} {place}")))
        for _ in range(r.randint(0, 6)):
            s.append(chat(r))
        s.append(r.choice(("HW CPY", "HW CPY?", "HW?", "BK", "SO HW?", "HW COPY?", "OK?", "")))
        s.append(r.choice((f"{you} DE {me} {r.choice(('KN', 'K', 'AR KN', 'AR K', 'AR'))}", "BK", "BK BK", f"DE {me} K")))
        return sep.join(x for x in s if x.strip())

    out.append(over(a, b, n1, n2, q1, True))
    out.append(over(b, a, n2, n1, q2, True))
    for _ in range(r.randint(0, 3)):
        out.append(over(a, b, n1, n2, q1, False))
        out.append(over(b, a, n2, n1, q2, False))
    s = f"{r.choice(('R', 'R R', 'FB', 'OK'))} {n2}{sep}{r.choice(PHRASES[:12])}{sep}{r.choice(PHRASES[33:62])}{sep}{r.choice(('73', '73 73', '73 ES GL', '73 TU', 'VY 73', 'BEST 73'))} {b} DE {a} {r.choice(('SK', 'SK TU', 'SK E E', 'TU SK', 'AR SK', 'TU EE', 'SK EE'))}"
    out.append(s)
    out.append(r.choice(("TU EE", "TU 73 EE", "73", "GL 73 EE", "R 73 SK", "EE", "E E", "TU", "DIT DIT", "73 E E", "SK E E", f"73 DE {b} SK E E", f"TU {n1} 73 EE", f"TU {n1} GL 73")))
    return out


def bulletin(r):
    """the start and the odd figures of a transmission in plain text"""
    m = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC JANUARY FEBRUARY MARCH APRIL JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split()
    d = "MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY SATURDAY SUNDAY".split()
    return [r.choice((
        lambda: f"QST QST QST DE {call(r, True)} {call(r, True)} =",
        lambda: f"NR {r.randint(1, 999)} {r.choice(('R', 'W', 'P'))} {call(r, True)} {r.randint(5, 60)} {city(r)} {r.randint(0, 23):02d}{r.randint(0, 59):02d}Z {r.choice(m)} {r.randint(1, 31)}",
        lambda: f"{r.choice(d)}, {r.choice(m)} {r.randint(1, 31)}, {r.randint(1990, 2027)}.",
        lambda: f"FROM {r.randint(0, 23):02d}00 TO {r.randint(0, 23):02d}00 UTC ON {r.randint(1, 31)} {r.choice(m)}",
        lambda: f"ON {', '.join(str(x) + ' M' for x in sorted(r.sample((160, 80, 40, 30, 20, 17, 15, 12, 10, 6), r.randint(1, 4)), reverse=True))}. QSL VIA {call(r)}.",
        lambda: f"{r.choice(NAMES)}, {call(r)}, {r.choice(('WILL BE QRV FROM', 'IS QRV AS', 'IS NOW ACTIVE AS', 'WILL BE ACTIVE FROM', 'PLANS TO BE QRV AS'))} {r.choice((call(r), city(r)))} {r.choice(('UNTIL', 'FROM', 'ON'))} {r.choice(m)} {r.randint(1, 31)}.",
        lambda: f"ACTIVITY IS ON {r.choice((160, 80, 40, 20))} TO {r.choice((10, 6))} METERS USING {r.choice(('CW', 'CW AND SSB', 'SSB', 'CW, SSB AND FT8', 'RTTY'))}.",
        lambda: f"SOLAR FLUX {r.randint(65, 250)} A INDEX {r.randint(0, 40)} K INDEX {r.randint(0, 6)}",
        lambda: f"THE {r.choice(('AVERAGE', 'DAILY', 'WEEKLY', 'PREDICTED'))} {r.choice(('SUNSPOT NUMBER', 'SOLAR FLUX', 'A INDEX', 'PLANETARY A INDEX'))} {r.choice(('WAS', 'IS', 'ROSE TO', 'FELL TO'))} {r.randint(0, 250)}.{r.randint(0, 9)}.",
        lambda: f"= END OF {r.randint(5, 35)} WPM TEXT = QST DE {call(r, True)}",
        lambda: f"NOW {r.choice((5, 7, 10, 13, 15, 18, 20, 25, 30, 35))} WPM = TEXT IS FROM {r.choice(m)} {r.randint(1980, 2027)} QST"))()]


def misc(r):
    c = call(r)
    return [r.choice((
        lambda: f"VVV VVV DE {c}", lambda: f"VVV DE {c}/B {grid(r)}", lambda: f"{c}/B {grid(r)} {r.choice((1, 5, 10, 25))}W", lambda: f"DE {c}", lambda: f"DE {c} K",
        lambda: f"{c} {c}", lambda: c, lambda: f"{c} DE {call(r)}", lambda: f"QRZ? DE {c}", lambda: f"QRL? DE {c}", lambda: f"TEST DE {c}", lambda: r.choice(QUESTIONS),
        lambda: f"{r.choice(GREET[:4])} {r.choice(NAMES)}", lambda: f"TU {r.choice(NAMES)}", lambda: f"{r.choice(GREET[:4])} {r.choice(NAMES)} UR {rst(r)}", lambda: r.choice(PHRASES),
        lambda: f"NR {serial(r)} {serial(r)}", lambda: f"UP {r.randint(1, 5)}", lambda: f"{c} UP", lambda: f"{c} UP {r.randint(1, 5)}", lambda: r.choice(QCODES) + r.choice(("", "?", " K")),
        lambda: " ".join("".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(5)) for _ in range(r.randint(2, 6))),
        lambda: " ".join("".join(r.choice("0123456789") for _ in range(5)) for _ in range(r.randint(2, 5))),
        lambda: " ".join("".join(r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(5)) for _ in range(r.randint(2, 6)))))()]


def lines(seed, n):
    r = random.Random(seed)
    out = []
    while len(out) < n:
        out += r.choices((contest, activator, qso, bulletin, misc), weights=(26, 20, 16, 12, 32))[0](r)
    return [" ".join(x.split()) for x in out[:n]]


if __name__ == "__main__":
    a = sys.argv[1:]
    for x in lines(int(a[a.index("--seed") + 1]) if "--seed" in a else 1, int(a[a.index("--lines") + 1]) if "--lines" in a else 40):
        print(x)
