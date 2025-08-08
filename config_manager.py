# config_manager.py
import json
import os
from datetime import datetime, timedelta

class ConfigManager:
    """JSON 파일을 이용해 하드웨어 설정, 프리셋, 통계를 관리하는 클래스"""

    def __init__(self, hardware_path='hardware_config.json', presets_path='presets.json', stats_path='stats.json'):
        self.paths = {
            'hardware': hardware_path,
            'presets': presets_path,
            'stats': stats_path
        }
        self.config = self.load_all()

    def load_file(self, file_path, default_data):
        """지정된 경로의 JSON 파일을 읽고, 없으면 기본값으로 생성합니다."""
        if not os.path.exists(file_path):
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(default_data, f, indent=4)
            return default_data
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, FileNotFoundError):
            return default_data

    def save_file(self, file_path, data):
        """데이터를 지정된 경로의 JSON 파일에 저장합니다."""
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

    def load_all(self):
        """모든 설정 파일을 로드합니다."""
        config = {}
        # 기본 하드웨어 설정
        default_hardware = {
            "initial_pos_mm": 0,
            "up_pos_mm": 50,
            "down_pos_mm": 5,
            "up_speed_mms": 40,
            "down_speed_mms": 40
        }
        # 기본 프리셋 설정
        default_presets = {
            "기본 공정": {
                "down_hold_sec": 5,
                "up_hold_sec": 5,
                "repetitions": 10
            }
        }
        # 기본 통계 설정
        default_stats = {
            "last_boot_time": datetime.now().isoformat(),
            "total_uptime_sec": 0,
            "completions_success": 0,
            "completions_forced": 0
        }
        config['hardware'] = self.load_file(self.paths['hardware'], default_hardware)
        config['presets'] = self.load_file(self.paths['presets'], default_presets)
        config['stats'] = self.load_file(self.paths['stats'], default_stats)
        
        # 마지막 부팅 시간은 항상 현재로 업데이트
        config['stats']['last_boot_time'] = datetime.now().isoformat()
        self.save_file(self.paths['stats'], config['stats'])

        return config

    def get_config(self, key):
        """특정 설정 그룹을 반환합니다."""
        return self.config.get(key, {})

    def save_config(self, key, data):
        """특정 설정 그룹을 업데이트하고 파일에 저장합니다."""
        self.config[key] = data
        self.save_file(self.paths[key], data)

    def get_uptime_stats(self):
        """작동 시간 통계를 계산하여 반환합니다."""
        last_boot = datetime.fromisoformat(self.config['stats']['last_boot_time'])
        current_uptime = datetime.now() - last_boot
        
        total_uptime_sec = self.config['stats']['total_uptime_sec'] + current_uptime.total_seconds()
        
        # timedelta를 사용해 보기 쉽게 변환
        total_uptime_td = timedelta(seconds=int(total_uptime_sec))
        current_uptime_td = timedelta(seconds=int(current_uptime.total_seconds()))
        
        return {
            "current_uptime": str(current_uptime_td),
            "total_uptime": str(total_uptime_td),
        }
