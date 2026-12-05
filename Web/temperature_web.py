#!/usr/bin/env python3

from flask import Flask, jsonify, render_template_string
import glob
import os
import time

import smbus2
import bme280

app = Flask(__name__)

# ---------------------------------------
# Configuration
# ---------------------------------------

SENSOR_PATH = "/sys/bus/w1/devices/28-*"

REFRESH_INTERVAL = 5

# DS18B20 friendly names
SENSOR_NAMES = {
    "28-0121a0ad7517": "Hot (top of tank)",
    "28-0121a16e9022": "From Range (left top)",
    "28-0121a0a9c287": "To Range (left bottom)",
    "28-0121a1745a42": "Oil Hot (right top)",
    "28-0121a17f5018": "Oil Cold (right bottom)",
    "28-0121a14eddb5": "Cold (bottom of tank)"
}


# BME280 configuration
I2C_PORT = 1
BME280_ADDRESS = 0x76  # Change to 0x77 if required

# ---------------------------------------
# Initialise BME280
# ---------------------------------------

bme_bus = None
bme_calibration = None
bme_error = None

def initialise_bme280():

    global bme_bus, bme_calibration, bme_error

    try:
        bme_bus = smbus2.SMBus(I2C_PORT)

        bme_calibration = bme280.load_calibration_params(
            bme_bus,
            BME280_ADDRESS
        )

        bme_error = None

        print("BME280 initialised successfully")

    except Exception as error:

        bme_error = str(error)

        print("BME280 initialisation failed:", error)

# ---------------------------------------
# Read DS18B20
# ---------------------------------------

def read_temperature(device):

    filename = os.path.join(device, "w1_slave")

    try:

        with open(filename, "r") as f:
            lines = f.readlines()

        if not lines[0].strip().endswith("YES"):
            return None

        position = lines[1].find("t=")

        if position == -1:
            return None

        return float(
            lines[1][position + 2:]
        ) / 1000.0

    except (OSError, ValueError, IndexError):

        return None

# ---------------------------------------
# Get DS18B20 readings
# ---------------------------------------

def get_temperatures():

    sensors = sorted(glob.glob(SENSOR_PATH))

    readings = []

    for sensor in sensors:

        sensor_id = os.path.basename(sensor)

        name = SENSOR_NAMES.get(
            sensor_id,
            "Unknown (" + sensor_id + ")"
        )

        temperature = read_temperature(sensor)

        readings.append({
            "id": sensor_id,
            "name": name,
            "temperature": (
                round(temperature, 2)
                if temperature is not None else None
            ),
            "status": (
                "OK" if temperature is not None else "ERROR"
            )
        })

    return readings


# ---------------------------------------
# HTML dashboard
# ---------------------------------------

HTML = """
<!DOCTYPE html>
<html>

<head>

    <title>Raspberry Pi Environmental Monitor</title>

    <meta name="viewport"
          content="width=device-width, initial-scale=1">

    <style>

        body {
            font-family: Arial, sans-serif;
            background: #f0f2f5;
            margin: 0;
            padding: 20px;
            color: #333;
        }

        h1, h2 {
            text-align: center;
        }

        h1 {
            margin-bottom: 5px;
        }

        .subtitle {
            text-align: center;
            color: #777;
            margin-bottom: 30px;
        }

        .section {
            max-width: 1100px;
            margin: 30px auto;
        }

        .grid {
            display: grid;
            grid-template-columns:
                repeat(auto-fit, minmax(210px, 1fr));
            gap: 18px;
        }

        .card {
            background: white;
            border-radius: 12px;
            padding: 22px;
            text-align: center;
            box-shadow: 0 2px 8px #0001;
        }

        .card h3 {
            margin-top: 5px;
            color: #444;
        }

        .value {
            font-size: 36px;
            font-weight: bold;
            color: #16834a;
            margin: 15px 0;
        }

        .humidity {
            color: #1685c5;
        }

        .pressure {
            color: #8055aa;
        }

        .error {
            color: #d33;
            font-size: 20px;
        }

        .status {
            color: #888;
            font-size: 12px;
        }

        #updated {
            text-align: center;
            color: #777;
            margin-top: 20px;
        }

        footer {
            text-align: center;
            color: #888;
            margin-top: 35px;
        }

    </style>

</head>

<body>

    <h1>Raspberry Pi Environmental Monitor</h1>

    <div class="subtitle">
        Temperature, Humidity and Atmospheric Pressure
    </div>

    <div class="section">

        <h2>DS18B20 Temperature Sensors</h2>

        <div class="grid" id="ds18b20"></div>

    </div>

    <div class="section">

        <h2>BME280 Environmental Sensor</h2>

        <div class="grid" id="bme280"></div>

    </div>

    <div id="updated">Waiting for readings...</div>

    <footer>
        Raspberry Pi Environmental Monitoring System
    </footer>


<script>

function createCard(title, value, unit, cssClass, status) {

    const card = document.createElement("div");
    card.className = "card";

    const heading = document.createElement("h3");
    heading.textContent = title;

    const reading = document.createElement("div");
    reading.className = "value " + cssClass;
    reading.textContent = value;

    if (unit && value !== "Read error") {
        reading.textContent += " " + unit;
    }

    const statusText = document.createElement("div");
    statusText.className = "status";
    statusText.textContent = status;

    card.appendChild(heading);
    card.appendChild(reading);
    card.appendChild(statusText);

    return card;
}

async function updateTemperatures() {

    try {

        const response = await fetch("/api/temperatures");

        if (!response.ok) {
            throw new Error("HTTP error " + response.status);
        }

        const data = await response.json();

        // -------------------------------
        // DS18B20 sensors
        // -------------------------------

        const dsContainer =
            document.getElementById("ds18b20");

        dsContainer.innerHTML = "";

        if (data.ds18b20.length === 0) {

            dsContainer.textContent =
                "No DS18B20 sensors detected";

        }

        data.ds18b20.forEach(sensor => {

            let value = "Read error";
            let cssClass = "error";

            if (sensor.temperature !== null) {

                value = sensor.temperature.toFixed(2);
                cssClass = "";

            }

            dsContainer.appendChild(
                createCard(
                    sensor.name,
                    value,
                    "°C",
                    cssClass,
                    sensor.id + " | " + sensor.status
                )
            );

        });


        // -------------------------------
        // BME280 sensor
        // -------------------------------

        const bmeContainer =
            document.getElementById("bme280");

        bmeContainer.innerHTML = "";

        const bme = data.bme280;

        if (bme.status === "OK") {

            bmeContainer.appendChild(
                createCard(
                    "Temperature",
                    bme.temperature.toFixed(2),
                    "°C",
                    "",
                    "BME280"
                )
            );

            bmeContainer.appendChild(
                createCard(
                    "Humidity",
                    bme.humidity.toFixed(2),
                    "%",
                    "humidity",
                    "Relative humidity"
                )
            );

            bmeContainer.appendChild(
                createCard(
                    "Pressure",
                    bme.pressure.toFixed(2),
                    "hPa",
                    "pressure",
                    "Atmospheric pressure"
                )
            );

        } else {

            bmeContainer.appendChild(
                createCard(
                    "BME280",
                    "Read error",
                    "",
                    "error",
                    bme.error || "Sensor unavailable"
                )
            );

        }

        document.getElementById("updated").textContent =
            "Last updated: " +
            new Date().toLocaleTimeString();

    }

    catch (error) {

        document.getElementById("updated").textContent =
            "Unable to contact Raspberry Pi";

    }

}


// Initial reading
updateTemperatures();

// Automatic refresh
setInterval(updateTemperatures, 5000);

</script>

</body>
</html>
"""


# ---------------------------------------
# Flask routes
# ---------------------------------------

@app.route("/")
def index():

    return render_template_string(HTML)


@app.route("/api/temperatures")
def temperatures():

    return jsonify({
        "ds18b20": get_temperatures(),
        "bme280": read_bme280()
    })


# ---------------------------------------
# Start application
# ---------------------------------------

if __name__ == "__main__":

    initialise_bme280()

    try:

        app.run(
            host="0.0.0.0",
            port=5000,
            debug=False
        )

    finally:

        if bme_bus is not None:
            bme_bus.close()


