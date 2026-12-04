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

    netlist_content = data['netlist'].strip()
    
    # Añadir .op si no hay directiva de análisis
    if not re.search(r'\.(op|print|tran|ac|dc)\b', netlist_content, re.IGNORECASE):
        netlist_content += '\n.op'
    
    if not netlist_content.lower().endswith('.end'):
        netlist_content += '\n.end'

    with tempfile.NamedTemporaryFile(mode='w', suffix='.cir', delete=False) as f:
        # ngspice trata la primera línea como título
        f.write("Tryme-Assist Circuit\n")
        f.write(netlist_content)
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

        # 1. Buscar formato .op: "V(2)   6.000000e+00" o "v(2) = 6.0"
        match = re.search(r'[vV]\(([^)]+)\)\s*[=:]?\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)', result.stdout)
        
        # 2. Si no se encuentra, buscar en formato tabla (.print)
        if not match:
            lines = result.stdout.split('\n')
            for i, line in enumerate(lines):
                if re.search(r'[vV]\([^)]+\)', line):
                    # Es un encabezado, buscar en la siguiente línea
                    if i + 1 < len(lines):
                        nums = re.findall(r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)', lines[i+1])
                        if nums:
                            match = re.search(r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)', nums[-1])
                            break
        
        if match:
            # El grupo 2 es el valor en el primer formato, grupo 1 en el segundo
            value = float(match.group(2)) if match.lastindex and match.lastindex >= 2 else float(match.group(1))
            return jsonify({"status": "success", "spice_value": value, "simulation_raw": result.stdout}), 200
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