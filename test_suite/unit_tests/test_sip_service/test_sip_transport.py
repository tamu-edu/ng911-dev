# test_suite/unit_tests/test_sip_service/test_sip_transport.py
import socket
import time

from test_suite.services.stub_server.sip_service.sip_transport import SIPTransport


def test_sip_transport_udp_send_recv():
    t = SIPTransport("UDP", ("127.0.0.1", 0))
    t.start()
    local_addr = t.sock.getsockname()

    # Use a raw UDP socket as peer
    peer = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    peer.bind(("127.0.0.1", 0))
    peer_addr = peer.getsockname()

    # Send from peer to our transport
    peer.sendto(b"hello-udp", local_addr)
    data, addr = t.recv(timeout=0.5)
    assert data == b"hello-udp"
    assert addr[0] == "127.0.0.1"

    # Send back from transport to peer (addr passed explicitly)
    t.send(b"reply-udp", peer_addr)
    peer.settimeout(0.5)
    data2, addr2 = peer.recvfrom(65535)
    assert data2 == b"reply-udp"

    peer.close()
    t.stop()


def test_sip_transport_tcp_listen_and_client_outbound():
    request = (
        b"OPTIONS sip:server@localhost SIP/2.0\r\n" b"Content-Length: 0\r\n" b"\r\n"
    )

    response = b"SIP/2.0 200 OK\r\n" b"Content-Length: 0\r\n" b"\r\n"

    srv = SIPTransport("TCP", ("127.0.0.1", 0))
    srv.start()

    try:
        srv_addr = srv.sock.getsockname()

        cli = SIPTransport(
            "TCP",
            ("127.0.0.1", 0),
            remote=srv_addr,
        )
        cli.start()

        try:
            cli.send(request, srv_addr)

            time.sleep(0.1)

            data, addr = srv.recv(timeout=0.5)

            assert data == request
            assert addr[0] == "127.0.0.1"

            srv.send(response, addr)

            time.sleep(0.1)

            data2, addr2 = cli.recv(timeout=0.5)

            assert data2 == response

        finally:
            cli.stop()

    finally:
        srv.stop()
