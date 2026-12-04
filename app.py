import os, tempfile, subprocess, re
from flask import Flask, request, jsonify

app = Flask(__name__)

@app.route("/")
def home():
    return "¡Hola! El servidor tryme-assist está funcionando correctamente."

@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok"}), 200

@app.route('/verify', methods=['POST'])
def verify_circuit():
    data = request.get_json()
    if not data or 'netlist' not in data:
        return jsonify({"status": "error", "message": "No netlist provided"}), 400

    netlist_content = data['netlist']
    with tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False) as f:
        # ⚠️ IMPORTANTE: ngspice trata la primera línea como título.
        # Añadimos una línea de título para que el netlist se parsee correctamente.
        f.write("Tryme-Assist Circuit\n")
        f.write(netlist_content)
        if not netlist_content.strip().lower().endswith('.end'):
            f.write('\n.end\n')
        temp_file_path = f.name

    try:
        result = subprocess.run(['ngspice', '-b', temp_file_path], capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            return jsonify({
                "status": "error",
                "message": "SPICE Error",
                "returncode": result.returncode,
                "stderr": result.stderr,
                "stdout": result.stdout
            }), 500

        match = re.search(r'(v\([^)]+\)|i\([^)]+\))\s*=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)', result.stdout)
        if match:
            return jsonify({"status": "success", "spice_value": float(match.group(2)), "simulation_raw": result.stdout}), 200
        else:
            return jsonify({"status": "success", "spice_value": None, "simulation_raw": result.stdout}), 200

    except FileNotFoundError:
        return jsonify({"status": "error", "message": "ngspice no está instalado en el servidor"}), 500
    except subprocess.TimeoutExpired:
        return jsonify({"status": "error", "message": "Timeout"}), 504
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500
    finally:
        if os.path.exists(temp_file_path): os.remove(temp_file_path)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)