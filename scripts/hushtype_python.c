/* HushType-python: the Python interpreter inside HushType.app.
 *
 * macOS grants the app's permissions (Microphone, Input Monitoring,
 * Accessibility) to this executable, so it must not be a general purpose
 * Python that any program could start with its own code. It embeds Python
 * in isolated mode, starts from a fixed environment, and runs only:
 *
 *   - with no arguments: the hushtype app (started by the HushType launcher)
 *   - "--audio-helper <fd>": the microphone helper (hushtype/recorder.py),
 *     only when the socket on fd was created by this same signed program.
 *     The check uses the creator's audit token, which changes when a process
 *     execs, so another program cannot make the socket and then turn itself
 *     into HushType.
 *
 * Anything else is refused. make_app.sh builds it with -DPYVER="3.13".
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <Security/Security.h>
#include <crt_externs.h>
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define HELPER "from hushtype.recorder import helper_main; helper_main(%d)"

static int refuse(void) {
    fprintf(stderr, "HushType-python only runs HushType.\n");
    return 64;
}

/* Keep only a few variables, and a PATH of system folders, so nothing
   inherited can change which programs or files HushType uses. */
static void reset_environment(void) {
    static const char *keep[] = {"HOME", "USER", "LOGNAME", "TMPDIR", "LANG",
                                 "LC_ALL", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"};
    enum { N = sizeof(keep) / sizeof(keep[0]) };
    char *values[N];
    for (int i = 0; i < N; i++) {
        const char *v = getenv(keep[i]);
        values[i] = v ? strdup(v) : NULL;
    }
    static char *empty[] = {NULL};
    *_NSGetEnviron() = empty;
    for (int i = 0; i < N; i++) {
        if (values[i]) setenv(keep[i], values[i], 1);
        free(values[i]);
    }
    setenv("PATH", "/usr/bin:/bin:/usr/sbin:/sbin", 1);
}

/* The process that created the socket on fd passes this executable's own
   code signing requirement, checked by audit token. */
static int socket_made_by_self(int fd) {
    int ok = 0;
    audit_token_t token;
    socklen_t len = sizeof(token);
    SecCodeRef self = NULL, peer = NULL;
    SecRequirementRef req = NULL;
    CFDataRef data = NULL;
    CFDictionaryRef attrs = NULL;
    if (getsockopt(fd, SOL_LOCAL, LOCAL_PEERTOKEN, &token, &len) != 0) return 0;
    if (SecCodeCopySelf(kSecCSDefaultFlags, &self) != errSecSuccess) goto out;
    if (SecCodeCopyDesignatedRequirement((SecStaticCodeRef)self, kSecCSDefaultFlags,
                                         &req) != errSecSuccess) goto out;
    data = CFDataCreate(NULL, (const UInt8 *)&token, sizeof(token));
    const void *keys[] = {kSecGuestAttributeAudit};
    const void *values[] = {data};
    attrs = CFDictionaryCreate(NULL, keys, values, 1, &kCFTypeDictionaryKeyCallBacks,
                               &kCFTypeDictionaryValueCallBacks);
    if (SecCodeCopyGuestWithAttributes(NULL, attrs, kSecCSDefaultFlags, &peer)
        != errSecSuccess) goto out;
    ok = SecCodeCheckValidity(peer, kSecCSDefaultFlags, req) == errSecSuccess;
out:
    if (attrs) CFRelease(attrs);
    if (data) CFRelease(data);
    if (peer) CFRelease(peer);
    if (req) CFRelease(req);
    if (self) CFRelease(self);
    return ok;
}

/* "--audio-helper <fd>" with fd a plain number from 3 to 1023, or -1. */
static int helper_fd(int argc, char **argv) {
    if (argc != 3 || strcmp(argv[1], "--audio-helper") != 0) return -1;
    const char *s = argv[2];
    size_t n = strlen(s);
    if (n == 0 || n > 4 || strspn(s, "0123456789") != n) return -1;
    int fd = atoi(s);
    return fd >= 3 && fd < 1024 ? fd : -1;
}

static void check(PyStatus status) {
    if (PyStatus_Exception(status)) Py_ExitStatusException(status);
}

int main(int argc, char **argv) {
    char exe[PATH_MAX], self[PATH_MAX], dir[PATH_MAX], path[PATH_MAX + 64], home[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0 || !realpath(exe, self)) return 70;
    strlcpy(dir, self, sizeof(dir));
    snprintf(path, sizeof(path), "%s/../Frameworks/Python.framework/Versions/%s",
             dirname(dir), PYVER);
    if (!realpath(path, home)) return 70;

    char code[128] = "";
    if (argc > 1) {
        int fd = helper_fd(argc, argv);
        if (fd < 0 || !socket_made_by_self(fd)) return refuse();
        snprintf(code, sizeof(code), HELPER, fd);
    }
    reset_environment();

    PyPreConfig pre;
    PyPreConfig_InitIsolatedConfig(&pre);
    pre.utf8_mode = 1; /* apps start with no locale; log and paste text is UTF-8 */
    check(Py_PreInitialize(&pre));

    PyConfig config;
    PyConfig_InitIsolatedConfig(&config);
    config.install_signal_handlers = 1;
    config.write_bytecode = 0; /* the signed bundle is read only */
    char *args[] = {self};
    check(PyConfig_SetBytesArgv(&config, 1, args));
    check(PyConfig_SetBytesString(&config, &config.home, home));
    check(PyConfig_SetBytesString(&config, &config.executable, self));
    check(PyConfig_SetBytesString(&config, &config.program_name, self));
    if (code[0])
        check(PyConfig_SetBytesString(&config, &config.run_command, code));
    else
        check(PyConfig_SetBytesString(&config, &config.run_module, "hushtype"));
    PyStatus status = Py_InitializeFromConfig(&config);
    PyConfig_Clear(&config);
    check(status);
    return Py_RunMain();
}
