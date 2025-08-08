# app.py
from flask import Flask, render_template, request, jsonify, redirect, url_for
import atexit
from motor import MotorController
from config_manager import ConfigManager

app = Flask(__name__)

# 전역 객체 생성
cm = ConfigManager()
motor = MotorController(cm)

# 앱 종료 시 총 작동 시간 저장
def save_uptime_on_exit():
    stats = cm.get_config('stats')
    uptime_stats = cm.get_uptime_stats()
    # "0:00:15" 같은 형태의 문자열에서 초만 추출
    total_seconds = sum(x * int(t) for x, t in zip([3600, 60, 1], uptime_stats['total_uptime'].split(":")))
    stats['total_uptime_sec'] = total_seconds
    cm.save_config('stats', stats)
    print("Total uptime saved on exit.")

atexit.register(save_uptime_on_exit)

@app.route("/")
def index():
    """메인 공정 제어 페이지"""
    return render_template('index.html', 
                           presets=cm.get_config('presets'),
                           stats=cm.get_config('stats'))

@app.route("/settings", methods=['GET', 'POST'])
def settings():
    """하드웨어 및 프리셋 설정 페이지"""
    if request.method == 'POST':
        # 폼 데이터 처리
        form_type = request.form.get('form_type')
        
        if form_type == 'hardware':
            hw_config = cm.get_config('hardware')
            hw_config['initial_pos_mm'] = float(request.form.get('initial_pos_mm'))
            hw_config['up_pos_mm'] = float(request.form.get('up_pos_mm'))
            hw_config['down_pos_mm'] = float(request.form.get('down_pos_mm'))
            hw_config['up_speed_mms'] = float(request.form.get('up_speed_mms'))
            hw_config['down_speed_mms'] = float(request.form.get('down_speed_mms'))
            cm.save_config('hardware', hw_config)

        elif form_type == 'set_position':
            new_pos = request.form.get('current_position_mm')
            motor.set_current_position(new_pos)

        elif form_type == 'save_preset':
            presets = cm.get_config('presets')
            preset_name = request.form.get('preset_name')
            if preset_name:
                presets[preset_name] = {
                    "down_hold_sec": int(request.form.get('down_hold_sec')),
                    "up_hold_sec": int(request.form.get('up_hold_sec')),
                    "repetitions": int(request.form.get('repetitions'))
                }
                cm.save_config('presets', presets)

        elif form_type == 'delete_preset':
            presets = cm.get_config('presets')
            preset_to_delete = request.form.get('preset_to_delete')
            if preset_to_delete in presets:
                del presets[preset_to_delete]
                cm.save_config('presets', presets)

        return redirect(url_for('settings'))

    return render_template('settings.html', 
                           hardware=cm.get_config('hardware'),
                           presets=cm.get_config('presets'),
                           current_pos=motor.get_status()['current_position_mm'])

@app.route('/process/action', methods=['POST'])
def process_action():
    """공정 시작/중지 액션 처리"""
    action = request.form.get('action')

    if action == 'start':
        params = {
            "down_hold_sec": int(request.form.get('down_hold_sec')),
            "up_hold_sec": int(request.form.get('up_hold_sec')),
            "repetitions": int(request.form.get('repetitions'))
        }
        motor.start_process(params)
    
    elif action == 'stop':
        motor.force_stop()

    return redirect(url_for('index'))


@app.route("/status")
def status():
    """실시간 상태 정보를 JSON으로 반환 (AJAX 호출용)"""
    uptime_data = cm.get_uptime_stats()
    full_stats = cm.get_config('stats')
    
    response = {
        'motor': motor.get_status(),
        'stats': {
            'current_uptime': uptime_data['current_uptime'],
            'total_uptime': uptime_data['total_uptime'],
            'completions_success': full_stats['completions_success'],
            'completions_forced': full_stats['completions_forced']
        }
    }
    return jsonify(response)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
