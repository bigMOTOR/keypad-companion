# Long-lived reader: prints one JSON line per input line and exits on EOF.
# Every new process that opens CoreGraphics leaks a WindowServer Mach port, so never spawn this per reading.
import ctypes, json, sys
cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
ds = ctypes.CDLL('/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices')
cg.CGMainDisplayID.restype = ctypes.c_uint32
cg.CGDisplayIsAsleep.argtypes = [ctypes.c_uint32]
cg.CGDisplayIsAsleep.restype = ctypes.c_bool
ds.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
ds.DisplayServicesGetBrightness.restype = ctypes.c_int
cf.CFRunLoopRunInMode.argtypes = [ctypes.c_void_p, ctypes.c_double, ctypes.c_bool]
cf.CFRunLoopRunInMode.restype = ctypes.c_int32
default_mode = ctypes.c_void_p.in_dll(cf, 'kCFRunLoopDefaultMode')
handled_source = 4
# A registered callback plus a serviced run loop keep display state current in a long-lived process.
reconfiguration = ctypes.CFUNCTYPE(None, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p)
on_reconfiguration = reconfiguration(lambda *_: None)
cg.CGDisplayRegisterReconfigurationCallback.argtypes = [reconfiguration, ctypes.c_void_p]
cg.CGDisplayRegisterReconfigurationCallback(on_reconfiguration, None)

def read():
    while cf.CFRunLoopRunInMode(default_mode, 0, True) == handled_source:
        pass
    display = cg.CGMainDisplayID()
    if not display or cg.CGDisplayIsAsleep(display):
        return {'available': False, 'asleep': True}
    value = ctypes.c_float()
    result = ds.DisplayServicesGetBrightness(display, ctypes.byref(value))
    return {'available': result == 0, 'brightness': float(value.value) if result == 0 else None}

for _ in sys.stdin:
    print(json.dumps(read()), flush=True)
