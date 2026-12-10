/* Override __cxa_atexit to skip C++ static-destructor registration entirely.
   Safe for a batch process that's about to terminate anyway; sidesteps
   the double-free in libfesvr.so's global map teardown without touching
   any CVA6/Spike source. */
int __cxa_atexit(void (*func)(void *), void *arg, void *dso_handle) {
    return 0;
}
