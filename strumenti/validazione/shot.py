"""Serve la cartella del sito per le prove nel browser (usato da importazione_ccsds.py, angolo_beta.py, bordo_ellissoide.py): porta 8765, o quella di KEPLARIO_PORTA."""
import os, socket, subprocess, sys, time, pathlib
PORTA=int(os.environ.get('KEPLARIO_PORTA','8765')); BASE='http://127.0.0.1:%d/'%PORTA
def serve():
    s=socket.socket()
    if s.connect_ex(('127.0.0.1',PORTA))!=0:
        subprocess.Popen([sys.executable,'-m','http.server',str(PORTA),'--bind','127.0.0.1'],cwd=str(pathlib.Path(__file__).resolve().parents[2]),stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(0.8)
    s.close()
