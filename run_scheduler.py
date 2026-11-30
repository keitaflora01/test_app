"""Lance le planificateur des rappels. Arrêt : Ctrl+C."""
import logging

from services.scheduler import INTERVAL_MINUTES, build_scheduler

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    print(f"Planificateur KT Finance démarré (vérification toutes les {INTERVAL_MINUTES} min). Ctrl+C pour arrêter.")
    try:
        build_scheduler().start()
    except (KeyboardInterrupt, SystemExit):
        print("Planificateur arrêté.")
