/*
 * SMART GESTION Windows Native Desktop Launcher (Win 7 / 8 / 8.1 / 10 / 11)
 * Pure Win32 API C executable (Winver 0x0601 = Windows 7+).
 *
 * Modes:
 *  - Client Mode: reads smart-gestion-client.ini (or prompts / defaults to https://127.0.0.1:8443 or http://127.0.0.1:8000)
 *    and opens SMART GESTION in Chrome/Edge --app kiosk window (or default browser).
 *  - Central Server + Client Mode: if backend\ exists next to this EXE (or ..\..\backend),
 *    checks if server is already listening on 8443/8000; if not, starts uvicorn in background,
 *    waits until /api/v1/health responds, and opens the Desktop App window.
 */

#define _WIN32_WINNT 0x0601
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <string.h>

static int tcp_port_open(const char *host, int port) {
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 0;

    SOCKET sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (sock == INVALID_SOCKET) {
        WSACleanup();
        return 0;
    }

    u_long nonblock = 1;
    ioctlsocket(sock, FIONBIO, &nonblock);

    struct sockaddr_in addr;
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_port = htons((u_short)port);
    addr.sin_addr.s_addr = inet_addr(host);

    connect(sock, (struct sockaddr *)&addr, sizeof(addr));

    fd_set wfds;
    FD_ZERO(&wfds);
    FD_SET(sock, &wfds);
    struct timeval tv;
    tv.tv_sec = 0;
    tv.tv_usec = 450000; /* 450 ms */

    int ok = 0;
    if (select(0, NULL, &wfds, NULL, &tv) > 0) {
        int so_error = 0;
        int len = sizeof(so_error);
        getsockopt(sock, SOL_SOCKET, SO_ERROR, (char *)&so_error, &len);
        if (so_error == 0) ok = 1;
    }

    closesocket(sock);
    WSACleanup();
    return ok;
}

static int file_exists(const char *path) {
    DWORD attr = GetFileAttributesA(path);
    return (attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY));
}

static int dir_exists(const char *path) {
    DWORD attr = GetFileAttributesA(path);
    return (attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY));
}

static void open_app_window(const char *url) {
    const char *browsers[] = {
        "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
        "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
        "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
        NULL
    };

    char args[1024];
    snprintf(args, sizeof(args), "--app=%s", url);

    for (int i = 0; browsers[i] != NULL; i++) {
        if (file_exists(browsers[i])) {
            ShellExecuteA(NULL, "open", browsers[i], args, NULL, SW_SHOWNORMAL);
            return;
        }
    }
    ShellExecuteA(NULL, "open", url, NULL, NULL, SW_SHOWNORMAL);
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmdLine, int nShowCmd) {
    (void)hInst; (void)hPrev; (void)nShowCmd;

    char exe_path[MAX_PATH];
    GetModuleFileNameA(NULL, exe_path, MAX_PATH);
    char *last_slash = strrchr(exe_path, '\\');
    if (last_slash) *last_slash = '\0';

    /* 1. Check smart-gestion-client.ini for remote/LAN server URL override */
    char ini_path[MAX_PATH];
    snprintf(ini_path, sizeof(ini_path), "%s\\smart-gestion-client.ini", exe_path);

    char configured_url[512] = {0};
    if (file_exists(ini_path)) {
        GetPrivateProfileStringA("network", "server_url", "", configured_url, sizeof(configured_url), ini_path);
    }

    if (lpCmdLine && strncmp(lpCmdLine, "http", 4) == 0) {
        strncpy(configured_url, lpCmdLine, sizeof(configured_url) - 1);
    }

    if (configured_url[0] != '\0') {
        open_app_window(configured_url);
        return 0;
    }

    /* 2. Locate backend folder (either .\backend or ..\..\backend) */
    char root_dir[MAX_PATH];
    snprintf(root_dir, sizeof(root_dir), "%s", exe_path);

    char check_backend[MAX_PATH];
    snprintf(check_backend, sizeof(check_backend), "%s\\backend\\app\\main.py", root_dir);
    if (!file_exists(check_backend)) {
        snprintf(root_dir, sizeof(root_dir), "%s\\..\\..", exe_path);
        snprintf(check_backend, sizeof(check_backend), "%s\\backend\\app\\main.py", root_dir);
    }

    /* 3. If server is already running locally, open immediately */
    if (tcp_port_open("127.0.0.1", 8443)) {
        open_app_window("https://127.0.0.1:8443");
        return 0;
    }
    if (tcp_port_open("127.0.0.1", 8000)) {
        open_app_window("http://127.0.0.1:8000");
        return 0;
    }

    /* 4. Start local FastAPI backend if present */
    if (file_exists(check_backend)) {
        char backend_dir[MAX_PATH];
        snprintf(backend_dir, sizeof(backend_dir), "%s\\backend", root_dir);

        char uvicorn_exe[MAX_PATH];
        snprintf(uvicorn_exe, sizeof(uvicorn_exe), "%s\\.venv\\Scripts\\uvicorn.exe", backend_dir);

        char cert_file[MAX_PATH];
        char key_file[MAX_PATH];
        snprintf(cert_file, sizeof(cert_file), "%s\\deploy\\windows\\certs\\smart-gestion-lan.crt", root_dir);
        snprintf(key_file, sizeof(key_file), "%s\\deploy\\windows\\certs\\smart-gestion-lan.key", root_dir);

        int use_https = (file_exists(cert_file) && file_exists(key_file));
        int target_port = use_https ? 8443 : 8000;

        char cmd[2048];
        if (file_exists(uvicorn_exe)) {
            if (use_https) {
                snprintf(cmd, sizeof(cmd),
                    "\"%s\" app.main:app --host 0.0.0.0 --port 8443 --ssl-certfile \"%s\" --ssl-keyfile \"%s\"",
                    uvicorn_exe, cert_file, key_file);
            } else {
                snprintf(cmd, sizeof(cmd),
                    "\"%s\" app.main:app --host 0.0.0.0 --port 8000",
                    uvicorn_exe);
            }
        } else {
            snprintf(cmd, sizeof(cmd),
                "python -m uvicorn app.main:app --host 0.0.0.0 --port 8000");
        }

        STARTUPINFOA si;
        PROCESS_INFORMATION pi;
        ZeroMemory(&si, sizeof(si));
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;
        ZeroMemory(&pi, sizeof(pi));

        if (CreateProcessA(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, backend_dir, &si, &pi)) {
            CloseHandle(pi.hProcess);
            CloseHandle(pi.hThread);

            for (int tries = 0; tries < 30; tries++) {
                Sleep(400);
                if (tcp_port_open("127.0.0.1", target_port)) {
                    break;
                }
            }

            open_app_window(use_https ? "https://127.0.0.1:8443" : "http://127.0.0.1:8000");
            return 0;
        }
    }

    /* 5. Client-only machine without smart-gestion-client.ini configured yet */
    FILE *fp = fopen(ini_path, "w");
    if (fp) {
        fprintf(fp, "[network]\n; Set the Central Office Server IP or Tailscale IP below:\nserver_url=https://192.168.1.100:8443\n");
        fclose(fp);
    }

    MessageBoxA(
        NULL,
        "SMART GESTION Client Mode:\n\n"
        "Local server was not found on this PC.\n"
        "A configuration file 'smart-gestion-client.ini' has been created next to SmartGestion.exe.\n\n"
        "Edit 'server_url=https://<OFFICE_SERVER_IP>:8443' in smart-gestion-client.ini and launch SmartGestion.exe again.",
        "SMART GESTION v1.0.0 (Win 7 / 8 / 10 / 11)",
        MB_ICONINFORMATION | MB_OK
    );
    return 0;
}
