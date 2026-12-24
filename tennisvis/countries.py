"""Country codes. Tennis uses Olympic (IOC) codes; maps need ISO codes."""

_TABLE = """
AFG AFG Afghanistan|ALB ALB Albania|ALG DZA Algeria|AND AND Andorra|ANG AGO Angola|ANT ATG Antigua and Barbuda
ARG ARG Argentina|ARM ARM Armenia|ARU ABW Aruba|ASA ASM American Samoa|AUS AUS Australia|AUT AUT Austria|AZE AZE Azerbaijan
BAH BHS Bahamas|BAN BGD Bangladesh|BAR BRB Barbados|BDI BDI Burundi|BEL BEL Belgium|BEN BEN Benin|BER BMU Bermuda
BHU BTN Bhutan|BIH BIH Bosnia and Herzegovina|BIZ BLZ Belize|BLR BLR Belarus|BOL BOL Bolivia|BOT BWA Botswana|BRA BRA Brazil
BRN BHR Bahrain|BRU BRN Brunei|BUL BGR Bulgaria|BUR BFA Burkina Faso|CAM KHM Cambodia|CAN CAN Canada|CAY CYM Cayman Islands
CGO COG Congo|CHI CHL Chile|CHN CHN China|CIV CIV Côte d'Ivoire|CMR CMR Cameroon|COD COD DR Congo|COL COL Colombia
CPV CPV Cape Verde|CRC CRI Costa Rica|CRO HRV Croatia|CUB CUB Cuba|CUW CUW Curaçao|CYP CYP Cyprus|CZE CZE Czechia
DEN DNK Denmark|DJI DJI Djibouti|DOM DOM Dominican Republic|ECU ECU Ecuador|EGY EGY Egypt|ESA SLV El Salvador|ESP ESP Spain
EST EST Estonia|ETH ETH Ethiopia|FIJ FJI Fiji|FIN FIN Finland|FRA FRA France|GAB GAB Gabon|GBR GBR Great Britain|GEO GEO Georgia
GER DEU Germany|GHA GHA Ghana|GRE GRC Greece|GRN GRD Grenada|GUA GTM Guatemala|GUD GLP Guadeloupe|GUM GUM Guam|HAI HTI Haiti
HKG HKG Hong Kong|HON HND Honduras|HUN HUN Hungary|INA IDN Indonesia|IND IND India|IRI IRN Iran|IRL IRL Ireland|IRQ IRQ Iraq
ISL ISL Iceland|ISR ISR Israel|ISV VIR US Virgin Islands|ITA ITA Italy|JAM JAM Jamaica|JOR JOR Jordan|JPN JPN Japan
KAZ KAZ Kazakhstan|KEN KEN Kenya|KGZ KGZ Kyrgyzstan|KOR KOR South Korea|KOS XKX Kosovo|KSA SAU Saudi Arabia|KUW KWT Kuwait
LAT LVA Latvia|LBA LBY Libya|LES LSO Lesotho|LIB LBN Lebanon|LIE LIE Liechtenstein|LTU LTU Lithuania|LUX LUX Luxembourg
MAD MDG Madagascar|MAR MAR Morocco|MAS MYS Malaysia|MDA MDA Moldova|MDV MDV Maldives|MEX MEX Mexico|MGL MNG Mongolia
MKD MKD North Macedonia|MLI MLI Mali|MLT MLT Malta|MNE MNE Montenegro|MON MCO Monaco|MOZ MOZ Mozambique|MRI MUS Mauritius
MRN MTQ Martinique|MYA MMR Myanmar|NAM NAM Namibia|NCA NIC Nicaragua|NED NLD Netherlands|NEP NPL Nepal|NGR NGA Nigeria
NIG NER Niger|NMI MNP Northern Mariana Islands|NOR NOR Norway|NZL NZL New Zealand|OMA OMN Oman|PAK PAK Pakistan|PAN PAN Panama
PAR PRY Paraguay|PER PER Peru|PHI PHL Philippines|PNG PNG Papua New Guinea|POC PYF Pacific Oceania|POL POL Poland|POR PRT Portugal
PRK PRK North Korea|PUR PRI Puerto Rico|QAT QAT Qatar|REU REU Réunion|ROU ROU Romania|RSA ZAF South Africa|RUS RUS Russia|RWA RWA Rwanda
SAM WSM Samoa|SEN SEN Senegal|SEY SYC Seychelles|SGP SGP Singapore|SKN KNA Saint Kitts and Nevis|SLO SVN Slovenia|SMR SMR San Marino
SOL SLB Solomon Islands|SRB SRB Serbia|SRI LKA Sri Lanka|SUD SDN Sudan|SUI CHE Switzerland|SUR SUR Suriname|SVK SVK Slovakia
SWE SWE Sweden|SWZ SWZ Eswatini|SYR SYR Syria|TAN TZA Tanzania|TGA TON Tonga|THA THA Thailand|TJK TJK Tajikistan|TKM TKM Turkmenistan
TOG TGO Togo|TPE TWN Chinese Taipei|TTO TTO Trinidad and Tobago|TUN TUN Tunisia|TUR TUR Türkiye|UAE ARE United Arab Emirates
UGA UGA Uganda|UKR UKR Ukraine|URU URY Uruguay|USA USA United States|UZB UZB Uzbekistan|VEN VEN Venezuela|VIE VNM Vietnam
VIN VCT Saint Vincent and the Grenadines|YEM YEM Yemen|ZAM ZMB Zambia|ZIM ZWE Zimbabwe
TCH - Czechoslovakia|YUG - Yugoslavia|SCG - Serbia and Montenegro|URS - Soviet Union|FRG DEU West Germany|GDR DEU East Germany
AHO - Netherlands Antilles|CAF CAF Central African Republic|COK COK Cook Islands|ERI ERI Eritrea|GUY GUY Guyana|LAO LAO Laos
LCA LCA Saint Lucia|MAC MAC Macau|MHL MHL Marshall Islands|MTN MRT Mauritania|NCL NCL New Caledonia|PLE PSE Palestine|SLE SLE Sierra Leone
VAN VUT Vanuatu|ECA - Eastern Caribbean|BRI - British West Indies|ANZ - Australasia|CIS - Commonwealth of Independent States
BIR MMR Burma|HAW USA Hawaii|RHO ZWE Rhodesia|CEY LKA Ceylon|ROC RUS Russia|CAR - Caribbean|ITF - ITF
"""
NAMES, ISO3 = {}, {}
for _entry in _TABLE.replace("\n", "|").split("|"):
    if _entry:
        _ioc, _iso, _name = _entry.split(" ", 2)
        NAMES[_ioc] = _name
        if _iso != "-":
            ISO3[_ioc] = _iso

# ISO codes that sources use in place of IOC codes. Codes that are valid in both lists with
# different meanings (BRN is Bahrain in IOC and Brunei in ISO) are read as IOC.
_FROM_ISO = {iso: ioc for ioc, iso in ISO3.items() if iso != ioc and iso not in NAMES and ioc not in ("FRG", "GDR", "RHO", "CEY", "ROC", "BIR", "HAW")}
_FROM_ISO |= {"SIN": "SGP", "ROM": "ROU", "RUM": "ROU", "TRI": "TTO", "LBN": "LIB", "LEB": "LIB", "TRT": "TTO", "SAU": "KSA"}


def to_ioc(code):
    return _FROM_ISO.get(code, code) if code and code != "?" else None


def country_name(code):
    return NAMES.get(code, code or "")
