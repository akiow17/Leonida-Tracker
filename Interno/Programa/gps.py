"""Experimental, session-only, read-only Windows game position reader."""
import os, math, struct, threading

class GPS:
    def __init__(self, pid=None, address=None):
        self.pid=pid; self.address=address; self.handle=None; self.lock=threading.Lock()
        self.error='GPS desativado. Use Iniciar.bat.'
        if pid is None:return
        if os.name!='nt':self.error='GPS disponível somente no Windows.';return
        try:
            import ctypes as c
            from ctypes import wintypes as w
            self.c=c; k=c.WinDLL('kernel32',use_last_error=True);self.k=k
            k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];k.OpenProcess.restype=w.HANDLE
            k.CloseHandle.argtypes=[w.HANDLE];k.CloseHandle.restype=w.BOOL
            k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)];k.QueryFullProcessImageNameW.restype=w.BOOL
            k.ReadProcessMemory.argtypes=[w.HANDLE,c.c_void_p,c.c_void_p,c.c_size_t,c.POINTER(c.c_size_t)];k.ReadProcessMemory.restype=w.BOOL
            k.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD];k.WaitForSingleObject.restype=w.DWORD
            # SYNCHRONIZE + PROCESS_QUERY_LIMITED_INFORMATION + PROCESS_VM_READ only.
            self.handle=k.OpenProcess(0x100000|0x1000|0x10,False,pid)
            if not self.handle:raise OSError(c.get_last_error(),'Não foi possível abrir o processo. Confira PID e permissões.')
            buf=c.create_unicode_buffer(32768);size=w.DWORD(len(buf))
            if not k.QueryFullProcessImageNameW(self.handle,0,buf,c.byref(size)):raise OSError(c.get_last_error(),'Não foi possível verificar o processo.')
            if os.path.basename(buf.value).lower()!='larp.exe':raise ValueError('O PID não pertence a larp.exe.')
            self.error=''
        except Exception as e:
            self.error=str(e);self.close()
    def close(self):
        with self.lock:
            if self.handle:self.k.CloseHandle(self.handle);self.handle=None
    def poll(self):
        with self.lock:
            base={'enabled':self.pid is not None,'ok':False}
            if not self.handle:return {**base,'error':self.error}
            if self.k.WaitForSingleObject(self.handle,0)!=0x102:return {**base,'error':'Processo encerrado ou indisponível. Redescubra o endereço antes de reconectar.'}
            buf=self.c.create_string_buffer(12);n=self.c.c_size_t()
            if not self.k.ReadProcessMemory(self.handle,self.c.c_void_p(self.address),buf,12,self.c.byref(n)) or n.value!=12:return {**base,'error':'Endereço não legível nesta sessão. Confira no Cheat Engine.'}
            x,y,z=struct.unpack('<fff',buf.raw)
            if not all(math.isfinite(v) for v in (x,y,z)) or abs(x)>16384 or abs(y)>16384 or abs(z)>10000 or (abs(x)<.001 and abs(y)<.001 and abs(z)<.001):return {**base,'error':'Coordenadas implausíveis; confira o endereço.'}
            return {**base,'ok':True,'position':{'x':x,'y':y,'z':z},'pid':self.pid,'address':f'{self.address:X}'}
