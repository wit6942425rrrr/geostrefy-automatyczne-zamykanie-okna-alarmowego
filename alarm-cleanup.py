#!/usr/bin/env python3
"""
Traccar Alarm Geofence Cleanup Service
Automatycznie usuwa geostrefy czasowe (temporary) po wykryciu zdarzenia geofenceExit
"""

from flask import Flask, request, jsonify
import requests
import threading
import logging
import os
import sys

# Konfiguracja
TRACCAR_API_BASE = "http://localhost:8082"
TRACCAR_USER = os.environ.get("TRACCAR_USER", "admin")
TRACCAR_PASS = os.environ.get("TRACCAR_PASS", "")
DELAY_SECONDS = 30

# Konfiguracja logowania
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/var/log/traccar-alarm-cleanup.log')
    ]
)
logger = logging.getLogger('alarm-cleanup')

app = Flask(__name__)

def delete_geofence(geofence_id):
    """Usuwa geostrefę przez Traccar API"""
    try:
        url = f"{TRACCAR_API_BASE}/api/geofences/{geofence_id}"
        logger.info(f"Próba usunięcia geostrefy ID: {geofence_id}")
        
        response = requests.delete(
            url,
            auth=(TRACCAR_USER, TRACCAR_PASS),
            timeout=10
        )
        
        if response.status_code == 204:
            logger.info(f"✓ Pomyślnie usunięto geostrefę ID: {geofence_id}")
        else:
            logger.warning(f"Nieoczekiwany kod odpowiedzi {response.status_code} dla geostrefy {geofence_id}")
            
    except requests.exceptions.RequestException as e:
        logger.error(f"✗ Błąd podczas usuwania geostrefy {geofence_id}: {e}")
    except Exception as e:
        logger.error(f"✗ Nieoczekiwany błąd: {e}")

@app.route('/alarm-cleanup', methods=['POST'])
def handle_alarm_cleanup():
    """Obsługuje zdarzenia geofenceExit z Traccar"""
    try:
        payload = request.get_json()
        
        if not payload:
            logger.warning("Otrzymano puste żądanie")
            return jsonify({"status": "error", "message": "Empty payload"}), 400
        
        event = payload.get('event', {})
        geofence = payload.get('geofence', {})
        device = payload.get('device', {})
        
        event_type = event.get('type', '')
        
        # Loguj otrzymane zdarzenie
        logger.info(f"Zdarzenie: {event_type} | Urządzenie: {device.get('name', 'N/A')} (ID: {device.get('id', 'N/A')})")
        
        # Sprawdź czy to zdarzenie geofenceExit
        if event_type != 'geofenceExit':
            logger.debug(f"Ignoruję zdarzenie typu: {event_type}")
            return jsonify({"status": "ignored", "reason": "not geofenceExit"}), 200
        
        # Sprawdź czy geostrefa ma atrybut temporary
        attributes = geofence.get('attributes', {})
        is_temporary = attributes.get('temporary', False)
        
        if not is_temporary:
            logger.info(f"Geostrefa '{geofence.get('name', 'N/A')}' nie jest czasowa - pomijam")
            return jsonify({"status": "ignored", "reason": "not temporary"}), 200
        
        geofence_id = geofence.get('id')
        geofence_name = geofence.get('name', 'N/A')
        
        if not geofence_id:
            logger.error("Brak ID geostrefy w zdarzeniu")
            return jsonify({"status": "error", "message": "Missing geofence ID"}), 400
        
        # Zaplanuj usunięcie geostrefy po 30 sekundach
        logger.info(f"Zaplanowano usunięcie czasowej geostrefy '{geofence_name}' (ID: {geofence_id}) za {DELAY_SECONDS} sekund")
        timer = threading.Timer(DELAY_SECONDS, delete_geofence, args=[geofence_id])
        timer.daemon = True
        timer.start()
        
        return jsonify({
            "status": "scheduled",
            "geofence_id": geofence_id,
            "delay_seconds": DELAY_SECONDS
        }), 200
        
    except Exception as e:
        logger.error(f"✗ Błąd podczas przetwarzania żądania: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Sprawdzenie stanu serwisu"""
    return jsonify({
        "status": "healthy",
        "service": "traccar-alarm-cleanup",
        "delay_seconds": DELAY_SECONDS
    }), 200

if __name__ == '__main__':
    if not TRACCAR_PASS:
        logger.error("✗ BŁĄD: Brak hasła administratora Traccar!")
        logger.error("Ustaw zmienną środowiskową: export TRACCAR_PASS='twoje_haslo'")
        sys.exit(1)
    
    logger.info("=" * 60)
    logger.info("Traccar Alarm Geofence Cleanup Service")
    logger.info("=" * 60)
    logger.info(f"Traccar API: {TRACCAR_API_BASE}")
    logger.info(f"Użytkownik: {TRACCAR_USER}")
    logger.info(f"Opóźnienie usuwania: {DELAY_SECONDS} sekund")
    logger.info("Nasłuchiwanie na http://127.0.0.1:3001")
    logger.info("=" * 60)
    
    app.run(host='127.0.0.1', port=3001, debug=False)
