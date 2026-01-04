# Step-by-Step Guide to Building a Personal Carbon Footprint Tracker
# This guide will walk you through building a scalable Python application to track and calculate your daily carbon footprint based on inputs like travel, diet, and energy use. We'll start with a simple command-line tool and gradually add features like API integration for real-time data, visualizations, a web interface, and optional extras like a database and deployment.


# The app will:

#1. Accept user inputs for daily activities.
#2. Calculate CO2e emissions (carbon dioxide equivalent in kg) using standard emission factors (hardcoded initially) and real-time data where possible.
#3. Provide total emissions and simple reduction suggestions.
#4. Evolve into a web app with history tracking and charts.

#Prerequisites

#1. Basic knowledge of Python (variables, functions, loops).
#2. Internet access for API calls (we'll use a free API for real-time electricity carbon intensity).



#For real-time data, sign up for a free API key from Climatiq (climatiq.io). Their free tier allows 1,000 requests per month, which is plenty for personal use. You'll need the key for electricity emission factors (and optionally others).

# carbon_tracker.py

# Hardcoded emission factors


"""
EMISSION_FACTORS = {
    'travel': {
        'car': 0.192,  # kg CO2e per km
        'bus': 0.105,
        'flight': 0.255
    },
    'diet': {
        'beef': 27,  # kg CO2e per kg
        'chicken': 6.9,
        'vegetables': 2
    },
    'energy': {
        'electricity': 0.5  # kg CO2e per kWh (fallback)
    }
}  """

#CLIMATIQ_API_KEY = "VJFG8KJ1A964N3CNBXGTG0D26W"
import requests
from typing import Optional
import pandas as pd
from datetime import date
import matplotlib.pyplot as plt

# IMPORTANT: Replace with your real key (better: use os.getenv('CLIMATIQ_API_KEY'))
CLIMATIQ_API_KEY = "VJFG8KJ1A964N3CNBXGTG0D26W"

BASE_URL = "https://api.climatiq.io/data/v1/estimate"
HEADERS = {
    "Authorization": f"Bearer {CLIMATIQ_API_KEY}",
    "Content-Type": "application/json"
}

# Recommended data_version – start with "^21" (common in 2025–2026 examples)
# You can try "^26" or the latest from your account if you get version errors
DATA_VERSION = "^21"


def calculate_energy_emissions(
    kwh: float,
    location: str = "US",           # ISO 3166-1 alpha-2 code
    year: Optional[int] = None
) -> float:
    """
    Calculates CO₂e emissions from electricity consumption.
    Uses grid mix (most common for personal footprint).
    """
    if kwh <= 0:
        return 0.0

    payload = {
        "emission_factor": {
            "activity_id": "electricity-supply_grid-source_residual_mix",   # Most common & stable
            # Alternative popular ids: "electricity-supply_grid-source_supplier_mix"
            "region": location.upper(),
            "data_version": DATA_VERSION
        },
        "parameters": {
            "energy": kwh,
            "energy_unit": "kWh"
        }
    }

    if year:
        payload["emission_factor"]["year"] = year

    try:
        response = requests.post(BASE_URL, json=payload, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return float(response.json()["co2e"])

    except Exception as e:
        print(f"Energy API error: {e}")
        if 'response' in locals():
            print("Response details:", response.text)
        # Fallback: ~global average 2024–2025
        return kwh * 0.45


def calculate_travel_emissions(
    mode: str,
    distance: float,
    passengers: int = 1,
    location: str = "US"
) -> float:
    """
    Calculates CO₂e for passenger travel (per trip, respects passengers).
    Modes: car, bus, train, flight_short, flight_long, taxi
    """
    if distance <= 0:
        return 0.0

    # Current most representative activity_ids (from Climatiq explorer & docs)
    MODE_MAPPING = {
        "car":          "passenger_vehicle-vehicle_type_car-fuel_source_na-engine_size_na-vehicle_age_na-vehicle_weight_na",
        "bus":          "passenger_vehicle-vehicle_type_bus-fuel_source_na-distance_na-engine_size_na",
        "train":        "passenger_train-route_type_na-fuel_source_na",                 # subway/regional average
        "flight_short": "passenger_flight-route_type_domestic-distance_class_short-haul",
        "flight_long":  "passenger_flight-route_type_international-distance_class_long-haul",
        "taxi":         "passenger_vehicle-vehicle_type_taxi-fuel_source_na-distance_na-engine_size_na"
    }

    activity_id = MODE_MAPPING.get(mode.lower())
    if not activity_id:
        print(f"Unknown mode '{mode}', using average car fallback")
        activity_id = MODE_MAPPING["car"]

    payload = {
        "emission_factor": {
            "activity_id": activity_id,
            "region": location.upper(),
            "data_version": DATA_VERSION
        },
        "parameters": {
            "distance": distance,
            "distance_unit": "km",
            "passengers": max(1, passengers)
        }
    }

    try:
        response = requests.post(BASE_URL, json=payload, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return float(response.json()["co2e"])

    except Exception as e:
        print(f"Travel API error ({mode}): {e}")
        if 'response' in locals():
            print("Response:", response.text)

        # Fallback values (kg CO₂e per passenger-km, approx 2024–2025 averages)
        FALLBACKS = {
            "car":    0.170,
            "bus":    0.080,
            "train":  0.040,
            "flight_short": 0.180,
            "flight_long":  0.100,
            "taxi":   0.210
        }
        fallback_rate = FALLBACKS.get(mode.lower(), FALLBACKS["car"])
        return distance * fallback_rate * (1 / max(1, passengers))


def calculate_diet_emissions(
    food: str,
    amount: float,              # in kg
    location: str = "global"
) -> float:
    """
    Calculates CO₂e from food consumption (weight-based).
    Foods: beef, chicken, pork, fish, vegetables, rice, milk, cheese, eggs
    """
    if amount <= 0:
        return 0.0

    # Current representative activity_ids for food (from agriculture/consumer goods categories)
    FOOD_MAPPING = {
        "beef":       "livestock_farming-type_cattle-beef-herd",                    # Most common beef factor
        "chicken":    "livestock_farming-type_poultry-chicken-meat",
        "pork":       "livestock_farming-type_pigs",
        "fish":       "fisheries-type_fish_farmed",                                 # Farmed is more common
        "vegetables": "arable_farming-type_vegetables",
        "rice":       "arable_farming-type_rice",
        "milk":       "livestock_farming-type_cattle-milk",
        "cheese":     "consumer_goods-type_dairy_products_cheese",
        "eggs":       "livestock_farming-type_poultry-eggs"
    }

    activity_id = FOOD_MAPPING.get(food.lower())
    if not activity_id:
        print(f"Unknown food '{food}', using beef fallback (worst case)")
        activity_id = FOOD_MAPPING["beef"]

    payload = {
        "emission_factor": {
            "activity_id": activity_id,
            "data_version": DATA_VERSION
        },
        "parameters": {
            "weight": amount,
            "weight_unit": "kg"
        }
    }

    if location.lower() != "global":
        payload["emission_factor"]["region"] = location.upper()

    try:
        response = requests.post(BASE_URL, json=payload, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return float(response.json()["co2e"])

    except Exception as e:
        print(f"Food API error ({food}): {e}")
        if 'response' in locals():
            print("Response:", response.text)

        # Fallback values (kg CO₂e per kg product, approx 2024–2025)
        FALLBACKS = {
            "beef":     27.0,
            "chicken":   6.9,
            "pork":      7.5,
            "fish":      4.0,
            "vegetables": 1.0,
            "rice":      3.0,
            "milk":      1.3,
            "cheese":   10.0,
            "eggs":      4.5
        }
        fallback_rate = FALLBACKS.get(food.lower(), FALLBACKS["chicken"])
        return amount * fallback_rate

def get_reduction_suggestions(total_emissions):
    if total_emissions > 10:  # Arbitrary threshold for "high"
        return "High emissions! Try switching to public transport, eating more plant-based, or reducing energy use."
    return "Good job! Keep it up."

def log_data(travel_em, diet_em, energy_em, total_em):
    today=date.today()
    data={'date': [today], 'travel': [travel_em], 'diet': [diet_em], 'energy':[energy_em], 'total': [total_em]}
    df=pd.DataFrame(data)
    try:
        existing = pd.read_csv('carbon_log.csv')
        df = pd.concat([existing, df], ignore_index=True)
    except FileNotFoundError:
        pass
    df.to_csv('carbon_log.csv', index=False)
    print("Data logged.")

def pyplot_history():
    try:
        df=pd.read_csv('carbon_log.csv')
        df['date']=pd.to_datetime(df['date'])
        plt.figure(figsize=(10,5))
        plt.plot(df['date'], df['total'], marker='o', label='Total Emissions')
        plt.bar(df['date'], df['travel'], label='Travel Emissions', alpha=0.5)
        plt.bar(df['date'], df['diet'], bottom=df['travel'], label='Diet', alpha=0.5)
        plt.bar(df['date'], df['energy'], bottom=df['travel'] + df['diet'], label='Energy', alpha=0.5)
        plt.xlabel('Date')
        plt.ylabel('kg CO2e')
        plt.title('Daily Carbon FootPrint History')
        plt.legend()
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.show()
    except FileNotFoundError:
        print("No log data yet")
    




def main(plot_history=None):
    print("Daily Carbon Footprint Tracker")

    # Travel input
    travel_mode = input("Travel mode (car/bus/flight/none): ").lower()
    travel_distance = float(input("Distance traveled (km): ") or 0)
    travel_em = calculate_travel_emissions(travel_mode, travel_distance)

    # Diet input (example: one food type for simplicity)
    diet_food = input("Main diet item (beef/chicken/vegetables/none): ").lower()
    diet_amount = float(input("Amount consumed (kg): ") or 0)
    diet_em = calculate_diet_emissions(diet_food, diet_amount)

    # Energy input
    energy_kwh = float(input("Electricity used (kWh): ") or 0)
    energy_em = calculate_energy_emissions(energy_kwh)

    total_em = travel_em + diet_em + energy_em
    print(f"\nTotal daily emissions: {total_em:.2f} kg CO2e")
    print(get_reduction_suggestions(total_em))

    print(log_data(travel_em, diet_em, energy_em, total_em))

    if input("View history? (y/n): ") == 'y':
        print(pd.read_csv('carbon_log.csv'))

    if input("Plot history? (y/n): ") == 'y':
        plot_history()

if __name__ == "__main__":
    main()


# Step 2: Add Real-Time Data Fetching with Requests
# Now, fetch real-time electricity carbon intensity using Climatiq API instead of the hardcoded 0.5 kg/kWh. This makes energy calculations location-specific (e.g., lower in renewable-heavy areas).
# Update the code:

# Add user input for location (country code, e.g., "US", "GB").
# Use Requests to POST to Climatiq's estimate endpoint.


