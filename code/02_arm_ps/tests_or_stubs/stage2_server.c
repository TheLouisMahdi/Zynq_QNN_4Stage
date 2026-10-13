#include "network_protocol.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET socket_handle_t;
#define CLOSE_SOCKET closesocket
#define BAD_SOCKET INVALID_SOCKET
#else
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
typedef int socket_handle_t;
#define CLOSE_SOCKET close
#define BAD_SOCKET (-1)
#endif

void zqnn_test_init(uint64_t now_us);
void zqnn_test_connect(bool connected);
void zqnn_test_set_time(uint64_t now_us);
void zqnn_test_step(uint64_t now_us);
void zqnn_test_temporal_fast_mode(void);

static bool send_all(socket_handle_t fd, const uint8_t *data, size_t bytes) {
    while (bytes) {
        int sent = send(fd, (const char *)data, (int)bytes, 0);
#ifndef _WIN32
        if (sent < 0 && errno == EINTR) continue;
#endif
        if (sent <= 0) return false;
        data += (size_t)sent;
        bytes -= (size_t)sent;
    }
    return true;
}

static bool flush_tx(socket_handle_t fd) {
    uint8_t packet[ZQNN_TX_PACKET_BYTES];
    size_t bytes;
    while (zqnn_net_pop_tx(packet, sizeof(packet), &bytes))
        if (!send_all(fd, packet, bytes)) return false;
    return true;
}

int main(int argc, char **argv) {
    socket_handle_t server_fd = BAD_SOCKET, client_fd = BAD_SOCKET;
    struct sockaddr_in addr;
    int one = 1;
    uint16_t port = argc > 1 ? (uint16_t)strtoul(argv[1], NULL, 10) : 55000u;
    bool fast_temporal = argc > 2 && strcmp(argv[2], "--fast-temporal") == 0;
    uint64_t sim_us = 10000;
    uint8_t rx[4096];
    int result = 0;
#ifdef _WIN32
    WSADATA winsock;
    if (WSAStartup(MAKEWORD(2, 2), &winsock) != 0) return 2;
#endif
    server_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (server_fd == BAD_SOCKET) { result = 2; goto done; }
    setsockopt(server_fd, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof(one));
    memset(&addr, 0, sizeof(addr));
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    if (bind(server_fd, (struct sockaddr *)&addr, sizeof(addr)) != 0 ||
        listen(server_fd, 1) != 0) { result = 3; goto done; }
    printf("READY %u\n", port);
    fflush(stdout);
    client_fd = accept(server_fd, NULL, NULL);
    if (client_fd == BAD_SOCKET) { result = 4; goto done; }

    zqnn_test_init(sim_us);
    zqnn_test_connect(true);
    if (fast_temporal) zqnn_test_temporal_fast_mode();
    for (;;) {
        fd_set read_set;
        struct timeval timeout = {0, 1000};
        int ready;
        FD_ZERO(&read_set);
        FD_SET(client_fd, &read_set);
        ready = select((int)client_fd + 1, &read_set, NULL, NULL, &timeout);
#ifndef _WIN32
        if (ready < 0 && errno == EINTR) continue;
#endif
        if (ready < 0) break;
        if (ready > 0 && FD_ISSET(client_fd, &read_set)) {
            int bytes = recv(client_fd, (char *)rx, sizeof(rx), 0);
            if (bytes <= 0) break;
            zqnn_test_set_time(sim_us);
            if (!zqnn_net_feed(rx, (size_t)bytes)) break;
        }
        sim_us += 1000;
        zqnn_test_step(sim_us);
        if (!flush_tx(client_fd)) break;
    }
    zqnn_test_connect(false);

done:
    if (client_fd != BAD_SOCKET) CLOSE_SOCKET(client_fd);
    if (server_fd != BAD_SOCKET) CLOSE_SOCKET(server_fd);
#ifdef _WIN32
    WSACleanup();
#endif
    return result;
}
