from flask import Flask, jsonify
from app.db import get_db_connection
from app.routes.events import events_bp
from app.routes.processing import processing_bp
from app.routes.day_close import day_close_bp
from app.routes.reports import reports_bp

def create_app():
    app = Flask(__name__)

    app.register_blueprint(events_bp)
    app.register_blueprint(processing_bp)
    app.register_blueprint(day_close_bp)
    app.register_blueprint(reports_bp)


    @app.route("/health", methods=["GET"])
    def health_check():
        try:
            connection = get_db_connection()

            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT 1")
                    cursor.fetchone()
            finally:
                connection.close()

            return jsonify({
                "status": "healthy",
                "database": "connected"
            }), 200

        except Exception:
            return jsonify({
                "status": "unhealthy",
                "database": "disconnected"
            }), 503

    return app