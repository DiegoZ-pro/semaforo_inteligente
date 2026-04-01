import cv2
import time
import numpy as np
from ultralytics import YOLO

from configuracion import CARRILES, VIDEOS, TIEMPO_AMARILLO, TIEMPO_VERDE_BASE
from controlador.pid import Controlador

VRD = (0, 255, 0)
AMR = (0, 255, 255)
RJO = (0, 0, 255)
OFF = (50, 50, 50)

AUTOS = ["car", "truck", "bus", "motorcycle"]

class Semaforo:

    def __init__(self):
        self.modelo = YOLO("yolov8n.pt")
        self.pid = Controlador()

        self.estado = {
            "norte": "rojo",
            "sur": "rojo",
            "este": "rojo",
            "oeste": "rojo"
        }

        self.cnt = {
            "norte": {"vehiculos": 0, "peatones": 0},
            "sur": {"vehiculos": 0, "peatones": 0},
            "este": {"vehiculos": 0, "peatones": 0},
            "oeste": {"vehiculos": 0, "peatones": 0}
        }

        self.caps = {
            "norte": cv2.VideoCapture(VIDEOS["norte"]),
            "sur": cv2.VideoCapture(VIDEOS["sur"]),
            "este": cv2.VideoCapture(VIDEOS["este"]),
            "oeste": cv2.VideoCapture(VIDEOS["oeste"])
        }

        self.t_restante = {c: 0 for c in CARRILES}
        self.ajuste = {c: 0 for c in CARRILES}

    def detectar_objetos(self, carril, frm):
        res = self.modelo(frm, verbose=False)
        n_autos = 0
        n_personas = 0

        for obj in res[0].boxes:
            cls = self.modelo.names[int(obj.cls)]
            x1, y1, x2, y2 = map(int, obj.xyxy[0])

            if cls in AUTOS:
                n_autos += 1
                cv2.rectangle(frm, (x1, y1), (x2, y2), VRD, 3)
                cv2.putText(frm, cls, (x1, y1 - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.2, VRD, 2)

            elif cls == "person":
                n_personas += 1
                cv2.rectangle(frm, (x1, y1), (x2, y2), (255, 0, 0), 3)
                cv2.putText(frm, "persona", (x1, y1 - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 0, 0), 2)

        self.cnt[carril]["vehiculos"] = n_autos
        self.cnt[carril]["peatones"] = n_personas
        return frm

    def poner_semaforo(self, frm, carril):
        est = self.estado[carril]
        ajuste = self.ajuste[carril]
        signo = "+" if ajuste >= 0 else ""

        # fondo panel info
        cv2.rectangle(frm, (0, 0), (420, 320), (0, 0, 0), -1)
        cv2.rectangle(frm, (0, 0), (420, 320), (80, 80, 80), 2)

        # texto
        cv2.putText(frm, carril.upper(), (10, 45),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.8, (255, 255, 255), 3)
        cv2.putText(frm, f"Autos:    {self.cnt[carril]['vehiculos']}", (10, 95),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, VRD, 2)
        cv2.putText(frm, f"Personas: {self.cnt[carril]['peatones']}", (10, 145),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 100, 0), 2)
        cv2.putText(frm, f"Tiempo:   {self.t_restante[carril]}s", (10, 195),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, AMR, 2)
        cv2.putText(frm, f"Base:     {TIEMPO_VERDE_BASE}s", (10, 245),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, (200, 200, 200), 2)
        cv2.putText(frm, f"Extra:    {signo}{ajuste}s", (10, 295),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 200, 255), 2)

        # semaforo
        cv2.rectangle(frm, (550, 5), (640, 220), (20, 20, 20), -1)
        cv2.rectangle(frm, (550, 5), (640, 220), (80, 80, 80), 2)

        cv2.circle(frm, (595, 50),  35, RJO if est == "rojo"     else OFF, -1)
        cv2.circle(frm, (595, 115), 35, AMR if est == "amarillo" else OFF, -1)
        cv2.circle(frm, (595, 180), 35, VRD if est == "verde"    else OFF, -1)

        if est == "rojo":
            cv2.circle(frm, (595, 50),  35, (255, 255, 255), 2)
        elif est == "amarillo":
            cv2.circle(frm, (595, 115), 35, (255, 255, 255), 2)
        elif est == "verde":
            cv2.circle(frm, (595, 180), 35, (255, 255, 255), 2)

        return frm

    def get_frames(self):
        fms = {}
        for carril in CARRILES:
            if self.estado[carril] == "rojo":
                if hasattr(self, '_ultimo_frame') and carril in self._ultimo_frame:
                    frm = self._ultimo_frame[carril].copy()
                else:
                    ok, frm = self.caps[carril].read()
                    if not ok or frm is None:
                        self.caps[carril].set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ok, frm = self.caps[carril].read()
                    if not hasattr(self, '_ultimo_frame'):
                        self._ultimo_frame = {}
                    self._ultimo_frame[carril] = frm.copy()
            else:
                ok, frm = self.caps[carril].read()
                if not ok:
                    self.caps[carril].set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frm = self.caps[carril].read()
                if not hasattr(self, '_ultimo_frame'):
                    self._ultimo_frame = {}
                self._ultimo_frame[carril] = frm.copy()

            frm = self.detectar_objetos(carril, frm)
            frm = self.poner_semaforo(frm, carril)
            frm = cv2.resize(frm, (640, 360))
            fms[carril] = frm
        return fms

    def mostrar(self, fms):
        arriba = np.hstack([fms["norte"], fms["sur"]])
        abajo  = np.hstack([fms["este"], fms["oeste"]])
        cv2.imshow("Semaforo Inteligente", np.vstack([arriba, abajo]))

    def ejecutar(self):
        print("iniciando sistema...")

        while True:
            fases = self.pid.ciclo(self.cnt)

            for fase in fases:
                par = fase["par"]
                tv = fase["tiempo_verde"]
                c_vrd = fase["carriles"]
                c_rjo = ["este", "oeste"] if par == "par_ns" else ["norte", "sur"]

                print(f"verde: {c_vrd} | rojo: {c_rjo} | {tv}s")

                for c in c_vrd:
                    self.estado[c] = "verde"
                    self.ajuste[c] = fase["ajuste"]   
                for c in c_rjo:
                    self.estado[c] = "rojo"
                    self.ajuste[c] = 0

                # fase verde
                t0 = time.time()
                while time.time() - t0 < tv:
                    seg_left = int(tv - (time.time() - t0))
                    for c in c_vrd: self.t_restante[c] = seg_left
                    for c in c_rjo: self.t_restante[c] = 0

                    self.mostrar(self.get_frames())
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        self.cerrar()
                        return

                # fase amarillo
                for c in c_vrd: self.estado[c] = "amarillo"

                t1 = time.time()
                while time.time() - t1 < TIEMPO_AMARILLO:
                    seg_left = int(TIEMPO_AMARILLO - (time.time() - t1))
                    for c in c_vrd: self.t_restante[c] = seg_left

                    self.mostrar(self.get_frames())
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        self.cerrar()
                        return

    def cerrar(self):
        for cap in self.caps.values():
            cap.release()
        cv2.destroyAllWindows()
        print("sistema cerrado")