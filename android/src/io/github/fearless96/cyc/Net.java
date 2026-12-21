package io.github.fearless96.cyc;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Multiplayer networking for the game, which runs in Pyodide and cannot open
 * connections itself. Lines of JSON over TCP, exactly like the computer
 * version (game/cyc/net.py), so phones and computers play together.
 * The Python side is game/cyc/mobile.py; tests/test_game.py has a stand-in
 * (FakeAndroidNet) with the same behaviour.
 */
class Net {
    static final String CLOSED = "\u0000";
    static final int DISCOVERY_PORT = 47475;

    // ---------------------------------------------------------- joining a game
    private Socket conn;
    private OutputStream out;
    private LinkedBlockingQueue<String> inbox = new LinkedBlockingQueue<>();

    synchronized String connect(String host, int port, String hello) {
        close();
        LinkedBlockingQueue<String> q = new LinkedBlockingQueue<>();
        inbox = q;
        try {
            Socket s = new Socket();
            s.connect(new InetSocketAddress(host, port), 10000);
            s.setSoTimeout(10000);
            s.setTcpNoDelay(true);
            OutputStream o = s.getOutputStream();
            o.write((hello + "\n").getBytes(StandardCharsets.UTF_8));
            o.flush();
            BufferedReader r = new BufferedReader(new InputStreamReader(s.getInputStream(), StandardCharsets.UTF_8));
            String first = r.readLine();
            if (first == null) throw new IOException("The host closed the connection.");
            s.setSoTimeout(0);
            conn = s;
            out = o;
            Thread t = new Thread(() -> {
                try {
                    String line;
                    while ((line = r.readLine()) != null) q.add(line);
                } catch (IOException e) { /* closed */ }
                q.add(CLOSED);
            });
            t.setDaemon(true);
            t.start();
            JSONObject j = new JSONObject();
            j.put("ok", true);
            j.put("first", first);
            return j.toString();
        } catch (Exception e) {
            try {
                JSONObject j = new JSONObject();
                j.put("ok", false);
                j.put("error", "Could not reach " + host + ":" + port + " (" + e.getMessage() + ")");
                return j.toString();
            } catch (Exception e2) { return "{\"ok\":false}"; }
        }
    }

    synchronized String send(String line) {
        try {
            if (out == null) return "not connected";
            out.write((line + "\n").getBytes(StandardCharsets.UTF_8));
            out.flush();
            return "";
        } catch (IOException e) {
            return e.getMessage() == null ? "closed" : e.getMessage();
        }
    }

    /** The next line from the host, "" after timeoutMs (0: do not wait), CLOSED when the connection ended. */
    String recv(int timeoutMs) {
        try {
            String s = timeoutMs > 0 ? inbox.poll(timeoutMs, TimeUnit.MILLISECONDS) : inbox.poll();
            return s == null ? "" : s;
        } catch (InterruptedException e) {
            return "";
        }
    }

    synchronized void close() {
        if (conn != null) {
            try { conn.close(); } catch (IOException e) { /* ignore */ }
        }
        conn = null;
        out = null;
    }

    /** Ask the local network which games are open (like net.discover()). */
    String discover(int timeoutMs) {
        JSONArray found = new JSONArray();
        Set<String> seen = new HashSet<>();
        try (DatagramSocket s = new DatagramSocket()) {
            s.setBroadcast(true);
            byte[] ask = "CYC_DISCOVER".getBytes(StandardCharsets.UTF_8);
            for (InetAddress a : broadcastAddresses()) {
                try { s.send(new DatagramPacket(ask, ask.length, a, DISCOVERY_PORT)); } catch (IOException e) { /* next */ }
            }
            long end = System.currentTimeMillis() + timeoutMs;
            byte[] buf = new byte[2048];
            while (true) {
                int left = (int) (end - System.currentTimeMillis());
                if (left <= 0) break;
                s.setSoTimeout(left);
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                try { s.receive(p); } catch (SocketTimeoutException e) { break; }
                try {
                    JSONObject j = new JSONObject(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8));
                    String ip = p.getAddress().getHostAddress();
                    if (!seen.add(ip + ":" + j.optInt("port"))) continue;
                    j.put("ip", ip);
                    found.put(j);
                } catch (Exception e) { /* not a game */ }
            }
        } catch (IOException e) { /* no network */ }
        return found.toString();
    }

    static List<InetAddress> broadcastAddresses() {
        List<InetAddress> out = new ArrayList<>();
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InterfaceAddress ia : ni.getInterfaceAddresses()) {
                    if (ia.getBroadcast() != null) out.add(ia.getBroadcast());
                }
            }
        } catch (Exception e) { /* ignore */ }
        try { out.add(InetAddress.getByName("255.255.255.255")); } catch (Exception e) { /* ignore */ }
        return out;
    }

    /** The phone's address on the local network (what friends type in to join). */
    static String localIp() {
        String best = "";
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!ni.isUp() || ni.isLoopback()) continue;
                for (InetAddress a : Collections.list(ni.getInetAddresses())) {
                    if (!(a instanceof Inet4Address)) continue;
                    String ip = a.getHostAddress();
                    if (a.isSiteLocalAddress() && (ni.getName().startsWith("wlan") || best.isEmpty())) best = ip;
                    else if (best.isEmpty()) best = ip;
                }
            }
        } catch (Exception e) { /* ignore */ }
        return best;
    }

    // ---------------------------------------------------------- hosting a game
    private ServerSocket server;
    private DatagramSocket discovery;
    private final Map<Integer, Socket> peers = new ConcurrentHashMap<>();
    private final LinkedBlockingQueue<JSONObject> events = new LinkedBlockingQueue<>();
    private final AtomicInteger nextId = new AtomicInteger();
    private volatile String info = "{}";

    synchronized String hostStart(int port) {
        hostStop();
        try {
            ServerSocket ss = new ServerSocket();
            ss.setReuseAddress(true);
            ss.bind(new InetSocketAddress(port));
            server = ss;
        } catch (IOException e) {
            return e.getMessage() == null ? "port in use" : e.getMessage();
        }
        final ServerSocket ss = server;
        Thread accept = new Thread(() -> {
            while (!ss.isClosed()) {
                try {
                    Socket c = ss.accept();
                    c.setTcpNoDelay(true);
                    int id = nextId.incrementAndGet();
                    peers.put(id, c);
                    event(id, "open", null);
                    Thread t = new Thread(() -> read(id, c));
                    t.setDaemon(true);
                    t.start();
                } catch (IOException e) {
                    break;
                }
            }
        });
        accept.setDaemon(true);
        accept.start();
        try {
            DatagramSocket d = new DatagramSocket(null);
            d.setReuseAddress(true);
            d.bind(new InetSocketAddress(DISCOVERY_PORT));
            discovery = d;
            Thread t = new Thread(() -> answerDiscovery(d));
            t.setDaemon(true);
            t.start();
        } catch (IOException e) { /* friends can still type the address */ }
        return "";
    }

    private void read(int id, Socket c) {
        try {
            BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8));
            String line;
            while ((line = r.readLine()) != null) event(id, "line", line);
        } catch (IOException e) { /* closed */ }
        peers.remove(id);
        try { c.close(); } catch (IOException e) { /* ignore */ }
        event(id, "close", null);
    }

    private void answerDiscovery(DatagramSocket d) {
        byte[] buf = new byte[256];
        while (!d.isClosed()) {
            try {
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                d.receive(p);
                String q = new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8).trim();
                if (!q.equals("CYC_DISCOVER")) continue;
                byte[] a = info.getBytes(StandardCharsets.UTF_8);
                d.send(new DatagramPacket(a, a.length, p.getAddress(), p.getPort()));
            } catch (IOException e) {
                if (d.isClosed()) break;
            }
        }
    }

    private void event(int id, String type, String data) {
        try {
            JSONObject j = new JSONObject();
            j.put("c", id);
            j.put("t", type);
            if (data != null) j.put("d", data);
            events.add(j);
        } catch (Exception e) { /* ignore */ }
    }

    /** Everything that happened since the last call: [{"c": id, "t": "open"|"line"|"close", "d": line}] */
    String hostPoll() {
        JSONArray a = new JSONArray();
        JSONObject j;
        while ((j = events.poll()) != null) a.put(j);
        return a.toString();
    }

    void hostSend(int id, String line) {
        Socket c = peers.get(id);
        if (c == null) return;
        try {
            synchronized (c) {
                OutputStream o = c.getOutputStream();
                o.write((line + "\n").getBytes(StandardCharsets.UTF_8));
                o.flush();
            }
        } catch (IOException e) {
            try { c.close(); } catch (IOException e2) { /* ignore */ }
        }
    }

    void hostClose(int id) {
        Socket c = peers.get(id);
        if (c == null) return;
        try { c.shutdownInput(); c.shutdownOutput(); } catch (IOException e) { /* ignore */ }
    }

    void hostInfo(String json) { info = json; }

    boolean hosting() { return server != null; }

    synchronized void hostStop() {
        if (server != null) {
            try { server.close(); } catch (IOException e) { /* ignore */ }
            server = null;
        }
        if (discovery != null) {
            discovery.close();
            discovery = null;
        }
        for (Socket c : peers.values()) {
            try { c.close(); } catch (IOException e) { /* ignore */ }
        }
        peers.clear();
        events.clear();
    }
}
