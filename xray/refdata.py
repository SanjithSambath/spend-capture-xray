"""Reference data shared by the simulator and the pipeline.

Real public codes: IATA airports, airline ticket prefixes (accounting codes),
card category codes (MCC) and hotel GDS chain codes. Hotel properties, the
regional agency and all people are synthetic.
"""

# Fixed FX to USD for the period (approximate; synthetic run uses these).
FX_TO_USD = {
    "USD": 1.0, "CAD": 0.73, "GBP": 1.27, "EUR": 1.08, "CHF": 1.12,
    "JPY": 0.0067, "SGD": 0.74, "AUD": 0.66, "INR": 0.012, "HKD": 0.128,
    "KRW": 0.00074,
}

# airport -> (city, country, region, currency)
AIRPORTS = {
    "JFK": ("New York", "US", "NA", "USD"),
    "SFO": ("San Francisco", "US", "NA", "USD"),
    "ORD": ("Chicago", "US", "NA", "USD"),
    "SEA": ("Seattle", "US", "NA", "USD"),
    "BOS": ("Boston", "US", "NA", "USD"),
    "ATL": ("Atlanta", "US", "NA", "USD"),
    "DFW": ("Dallas", "US", "NA", "USD"),
    "LAX": ("Los Angeles", "US", "NA", "USD"),
    "IAD": ("Washington", "US", "NA", "USD"),
    "AUS": ("Austin", "US", "NA", "USD"),
    "DEN": ("Denver", "US", "NA", "USD"),
    "YYZ": ("Toronto", "CA", "NA", "CAD"),
    "LHR": ("London", "GB", "EMEA", "GBP"),
    "CDG": ("Paris", "FR", "EMEA", "EUR"),
    "FRA": ("Frankfurt", "DE", "EMEA", "EUR"),
    "AMS": ("Amsterdam", "NL", "EMEA", "EUR"),
    "MAD": ("Madrid", "ES", "EMEA", "EUR"),
    "DUB": ("Dublin", "IE", "EMEA", "EUR"),
    "ZRH": ("Zurich", "CH", "EMEA", "CHF"),
    "MUC": ("Munich", "DE", "EMEA", "EUR"),
    "HND": ("Tokyo", "JP", "APAC", "JPY"),
    "SIN": ("Singapore", "SG", "APAC", "SGD"),
    "SYD": ("Sydney", "AU", "APAC", "AUD"),
    "BLR": ("Bengaluru", "IN", "APAC", "INR"),
    "HKG": ("Hong Kong", "HK", "APAC", "HKD"),
    "ICN": ("Seoul", "KR", "APAC", "KRW"),
    "BOM": ("Mumbai", "IN", "APAC", "INR"),
}

# Rough great-circle-ish coordinates for fare modelling.
COORDS = {
    "JFK": (40.6, -73.8), "SFO": (37.6, -122.4), "ORD": (42.0, -87.9), "SEA": (47.4, -122.3),
    "BOS": (42.4, -71.0), "ATL": (33.6, -84.4), "DFW": (32.9, -97.0), "LAX": (33.9, -118.4),
    "IAD": (38.9, -77.5), "AUS": (30.2, -97.7), "DEN": (39.9, -104.7), "YYZ": (43.7, -79.6),
    "LHR": (51.5, -0.5), "CDG": (49.0, 2.6), "FRA": (50.0, 8.6), "AMS": (52.3, 4.8),
    "MAD": (40.5, -3.6), "DUB": (53.4, -6.3), "ZRH": (47.5, 8.6), "MUC": (48.4, 11.8),
    "HND": (35.5, 139.8), "SIN": (1.4, 104.0), "SYD": (-33.9, 151.2), "BLR": (13.2, 77.7),
    "HKG": (22.3, 113.9), "ICN": (37.5, 126.4), "BOM": (19.1, 72.9),
}

# Airlines: code -> (name, ticket prefix / accounting code, branded MCC or 4511, hubs by region)
AIRLINES = {
    "UA": ("UNITED AIRLINES", "016", "3000", "NA"),
    "AA": ("AMERICAN AIRLINES", "001", "3001", "NA"),
    "DL": ("DELTA AIR LINES", "006", "3058", "NA"),
    "AC": ("AIR CANADA", "014", "3009", "NA"),
    "BA": ("BRITISH AIRWAYS", "125", "3005", "EMEA"),
    "LH": ("LUFTHANSA", "220", "3008", "EMEA"),
    "AF": ("AIR FRANCE", "057", "3007", "EMEA"),
    "JL": ("JAPAN AIRLINES", "131", "3006", "APAC"),
    "SQ": ("SINGAPORE AIRLINES", "618", "3075", "APAC"),
    "QF": ("QANTAS", "081", "3012", "APAC"),
}
TICKET_PREFIX_TO_CARRIER = {v[1]: k for k, v in AIRLINES.items()}

# Hotel chains: GDS chain code -> (brand, parent, branded lodging MCC or 7011, loyalty program)
CHAINS = {
    "MC": ("Marriott", "Marriott", "3509", "Bonvoy"),
    "CY": ("Courtyard", "Marriott", "7011", "Bonvoy"),
    "SI": ("Sheraton", "Marriott", "3503", "Bonvoy"),
    "WI": ("Westin", "Marriott", "3513", "Bonvoy"),
    "HH": ("Hilton", "Hilton", "3504", "Honors"),
    "HX": ("Hampton Inn", "Hilton", "3665", "Honors"),
    "DT": ("DoubleTree", "Hilton", "3692", "Honors"),
    "HY": ("Hyatt", "Hyatt", "3640", "World of Hyatt"),   # chain code approximate
    "IC": ("InterContinental", "IHG", "7011", "IHG One"),  # chain code approximate
}

OTAS = {
    "EXPEDIA": "Expedia",
    "BOOKING.COM": "Booking.com",
    "HOTELS.COM": "Hotels.com",
    "AGODA": "Agoda",
}

PROGRAM_TMC = "Program TMC"          # the managed program's agency (fees only)
REGIONAL_AGENCY = "Kaito Business Travel KK"   # fictional local agency, Japan
REGIONAL_AGENCY_COUNTRY = "JP"

# Cities with no program hotel content (no negotiated properties loaded).
NO_PROGRAM_CONTENT = {"Austin", "Dublin", "Bengaluru", "Denver"}

# Market nightly rate (USD, best available) by city; negotiated rates are below this.
CITY_BAR_USD = {
    "New York": 389, "San Francisco": 329, "Chicago": 259, "Seattle": 279, "Boston": 319,
    "Atlanta": 209, "Dallas": 199, "Los Angeles": 289, "Washington": 299, "Austin": 239,
    "Denver": 219, "Toronto": 249, "London": 339, "Paris": 309, "Frankfurt": 219,
    "Amsterdam": 279, "Madrid": 199, "Dublin": 259, "Zurich": 349, "Munich": 229,
    "Tokyo": 279, "Singapore": 289, "Sydney": 259, "Bengaluru": 149, "Hong Kong": 269,
    "Seoul": 219, "Mumbai": 169,
}

HOTEL_TAX = {"US": 0.15, "CA": 0.16, "GB": 0.20, "FR": 0.10, "DE": 0.07, "NL": 0.12,
             "ES": 0.10, "IE": 0.135, "CH": 0.08, "JP": 0.10, "SG": 0.17, "AU": 0.10,
             "IN": 0.18, "HK": 0.10, "KR": 0.10}

# Card category codes used by the normalizer.
MCC_AIR = set(str(c) for c in range(3000, 3300)) | {"4511"}
MCC_HOTEL = set(str(c) for c in range(3501, 3832)) | {"7011"}
MCC_TRAVEL_AGENCY = {"4722"}
MCC_CONFERENCE = {"7399", "8699", "7997"}

LINES_OF_BUSINESS = ["Sales", "Engineering", "Customer Success", "Marketing", "Finance",
                     "Research", "Operations", "Legal"]

FIRST_NAMES = ["James", "Mary", "Robert", "Patricia", "Michael", "Jennifer", "William",
               "Elizabeth", "David", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
               "Thomas", "Sarah", "Christopher", "Karen", "Daniel", "Nancy", "Matthew",
               "Margaret", "Anthony", "Sandra", "Andrew", "Ashley", "Joshua", "Kimberly",
               "Priya", "Arjun", "Wei", "Mei", "Hiroshi", "Yuki", "Kenji", "Aiko", "Sofia",
               "Lucas", "Amelie", "Jonas", "Ingrid", "Mateo", "Lucia", "Oliver", "Charlotte",
               "Noah", "Emma", "Liam", "Olivia", "Rahul", "Ananya", "Seo-yeon", "Min-jun",
               "Chloe", "Ethan", "Zoe", "Benjamin", "Isabella", "Samuel", "Grace", "Rene",
               "Jose", "Chloé", "Zoë", "Andre", "Sean", "Siobhan", "Takeshi", "Haruka"]
LAST_NAMES = ["Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
              "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Wilson", "Anderson",
              "Thomas", "Taylor", "Moore", "Jackson", "Martin", "Lee", "Thompson", "White",
              "Harris", "Clark", "Lewis", "Walker", "Hall", "Young", "Patel", "Sharma",
              "Iyer", "Chen", "Wang", "Liu", "Tanaka", "Suzuki", "Sato", "Takahashi", "Kim",
              "Park", "Choi", "Müller", "Schmidt", "Fischer", "Dubois", "Moreau", "Rossi",
              "García", "Fernández", "O'Brien", "Murphy", "Kelly", "Nguyen", "Okafor",
              "Haddad", "Novak", "Johansson", "Larsen", "Costa", "Silva", "Walsh", "Byrne"]

NICKNAMES = {"James": "Jim", "Robert": "Bob", "Michael": "Mike", "Jennifer": "Jen",
             "William": "Bill", "Elizabeth": "Liz", "Richard": "Rick", "Joseph": "Joe",
             "Thomas": "Tom", "Christopher": "Chris", "Daniel": "Dan", "Matthew": "Matt",
             "Margaret": "Peggy", "Anthony": "Tony", "Andrew": "Andy", "Joshua": "Josh",
             "Kimberly": "Kim", "Benjamin": "Ben", "Samuel": "Sam", "Patricia": "Pat",
             "Susan": "Sue", "Jessica": "Jess", "Isabella": "Bella", "Charlotte": "Charlie"}
