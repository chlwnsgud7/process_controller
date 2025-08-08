# motor.py
import time
import threading
import pigpio

# --- 테스트용 가상 pigpio ---
# class GpioDummy:
#    def set_mode(self, pin, mode): print(f"PIN {pin} | MODE: {mode}")
#    def write(self, pin, level): pass # print(f"PIN {pin} | WRITE: {level}")
#    def stop(self): print("GPIO STOP")

# class PigpioDummy:
#    def pi(self): return GpioDummy()
#    OUTPUT = "OUTPUT"

# pigpio = PigpioDummy()
# --- 여기까지 테스트용 코드 ---


class MotorController:
    # GPIO 핀 설정
    DIR = 2
    STEP = 3
    EN = 4
    MS1 = 17
    MS2 = 27

    # 모터 사양
    MOTOR_STEPS_PER_REV = 200
    LEAD_MM_PER_REV = 2.0  # 사용하는 리드 스크류/벨트에 맞춰 수정

    def __init__(self, config_manager):
        self.pi = pigpio.pi()
        self.cm = config_manager
        
        for pin in [self.DIR, self.STEP, self.EN, self.MS1, self.MS2]:
            self.pi.set_mode(pin, pigpio.OUTPUT)

        # eighth 스텝으로 고정
        self.microstep_divider = 8
        self.pi.write(self.MS1, 1)
        self.pi.write(self.MS2, 1)

        self.steps_per_mm = (self.MOTOR_STEPS_PER_REV * self.microstep_divider) / self.LEAD_MM_PER_REV

        # 상태 변수
        self.current_position_mm = 0.0
        self.is_moving = False
        self.is_enabled = False
        self.is_process_running = False
        self.process_thread = None
        self.stop_flag = threading.Event()

        self.enable() # 시작 시 모터 활성화
        self.go_to_initial_pos()

    def set_current_position(self, position_mm):
        """외부에서 현재 위치를 강제로 설정합니다."""
        self.current_position_mm = float(position_mm)

    def enable(self):
        self.pi.write(self.EN, 0) # EN 핀은 LOW일 때 활성화
        self.is_enabled = True

    def disable(self):
        self.pi.write(self.EN, 1)
        self.is_enabled = False

    def move_to(self, target_pos_mm, speed_mms):
        """모터를 지정된 위치로 이동합니다."""
        if not self.is_enabled or speed_mms <= 0:
            return

        self.is_moving = True

        # 이동 시작 전의 위치를 기록
        start_position_mm = self.current_position_mm
        
        distance_mm = target_pos_mm - start_position_mm
        if abs(distance_mm) < 0.001:
            self.is_moving = False
            return

        direction = 1 if distance_mm > 0 else 0
        self.pi.write(self.DIR, direction)

        total_steps = int(abs(distance_mm) * self.steps_per_mm)
        if total_steps == 0:
            self.is_moving = False
            return
            
        delay = 1.0 / (speed_mms * self.steps_per_mm)
        step_distance_mm = 1.0 / self.steps_per_mm
        
        steps_taken = 0
        for i in range(total_steps):
            if self.stop_flag.is_set():
                print("!! Movement interrupted by stop flag.")
                break
                
            self.pi.write(self.STEP, 1)
            time.sleep(delay / 2)
            self.pi.write(self.STEP, 0)
            time.sleep(delay / 2)
            
            # 실시간 UI 업데이트를 위해 임시로 위치를 업데이트
            if direction == 1:
                self.current_position_mm += step_distance_mm
            else:
                self.current_position_mm -= step_distance_mm

            steps_taken = i + 1

        # 1. 성공적으로 완료된 경우: 목표 위치에 정확히 맞춤
        if steps_taken == total_steps:
            self.current_position_mm = target_pos_mm
            print(f"Movement successful. Final position snapped to: {self.current_position_mm:.4f} mm")

        # 2. 강제로 중지된 경우: 실제 이동한 스텝 수로 위치를 재계산
        else:
            actual_moved_distance = steps_taken * step_distance_mm
            if direction == 1:
                self.current_position_mm = start_position_mm + actual_moved_distance
            else:
                self.current_position_mm = start_position_mm - actual_moved_distance
            print(f"Movement stopped. Final position recalculated to: {self.current_position_mm:.4f} mm")
            
        self.is_moving = False

    def go_to_initial_pos(self):
        """하드웨어 설정의 초기 위치로 이동합니다."""
        hw_config = self.cm.get_config('hardware')
        initial_pos = hw_config.get('initial_pos_mm', 0)
        speed = hw_config.get('up_speed_mms', 40)
        print(f"Moving to initial position: {initial_pos}mm")
        self.move_to(initial_pos, speed)

    def start_process(self, process_params):
        """공정을 별도의 스레드에서 시작합니다."""
        if self.is_process_running:
            return False

        self.is_process_running = True
        self.stop_flag.clear()
        
        # 스레드 생성 및 시작
        self.process_thread = threading.Thread(target=self._process_loop, args=(process_params,))
        self.process_thread.daemon = True
        self.process_thread.start()
        return True

    def _process_loop(self, params):
        """실제 공정을 수행하는 스레드 함수"""
        hw_config = self.cm.get_config('hardware')
        
        # 공정 파라미터 추출
        up_pos = hw_config.get('up_pos_mm')
        down_pos = hw_config.get('down_pos_mm')
        up_speed = hw_config.get('up_speed_mms')
        down_speed = hw_config.get('down_speed_mms')
        
        repetitions = params.get('repetitions')
        up_hold_sec = params.get('up_hold_sec')
        down_hold_sec = params.get('down_hold_sec')

        stats = self.cm.get_config('stats')

        for i in range(repetitions):
            if self.stop_flag.is_set():
                print("Process loop aborted.")
                break
            
            print(f"Cycle {i+1}/{repetitions}: Descending to {down_pos}mm")
            self.move_to(down_pos, down_speed)
            if self.stop_flag.is_set(): break
            
            print(f"Cycle {i+1}: Holding at bottom for {down_hold_sec}s")
            time.sleep(down_hold_sec)
            
            print(f"Cycle {i+1}: Ascending to {up_pos}mm")
            self.move_to(up_pos, up_speed)
            if self.stop_flag.is_set(): break

            print(f"Cycle {i+1}: Holding at top for {up_hold_sec}s")
            time.sleep(up_hold_sec)

        # 공정 종료 처리
        if self.stop_flag.is_set():
            stats['completions_forced'] += 1
            print("Process force-stopped. Preparing to return to initial position.")
            self.stop_flag.clear()
            
        else:
            stats['completions_success'] += 1
            print("Process completed successfully. Returning to initial position.")

        self.cm.save_config('stats', stats)
        self.go_to_initial_pos()
        self.is_process_running = False

    def force_stop(self):
        """진행 중인 공정을 강제로 중지시킵니다."""
        if self.is_process_running:
            self.stop_flag.set()
            if self.process_thread:
                self.process_thread.join(timeout=5) # 스레드가 종료될 때까지 최대 5초 대기
            print("Force stop command issued.")

    def get_status(self):
        """현재 모터의 모든 상태를 딕셔너리로 반환합니다."""
        return {
            "current_position_mm": round(self.current_position_mm, 3),
            "is_moving": self.is_moving,
            "is_enabled": self.is_enabled,
            "is_process_running": self.is_process_running
        }
