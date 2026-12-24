"""1. aşama testleri: graf, A*, köprü kapatma, hareket. Çizimsiz çalışır."""
import heapq
import json
import math
import random
import subprocess
import sys
import warnings

import pytest

from sim.config import ROOT, load_config, resolve
from sim.graph import CityGraph
from sim.graph_check import check_and_repair
from sim.pathfinding import astar, path_length
from sim.world import World


@pytest.fixture
def graph():
    cfg = load_config("sim")
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # düzeltilmiş dosya uyarı vermemeli
        return CityGraph.load(resolve(cfg["graph_path"]), cfg["bridges"]["names"])


def dijkstra(g, s, t):
    dist = {s: 0.0}
    pq = [(0.0, s)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == t:
            return d
        if d > dist[u]:
            continue
        if u != s and g.nodes[u].kind == "mekan":
            continue
        for v, eid in g.adj[u]:
            if eid in g.closed_edges:
                continue
            nd = d + g.edges[eid].length
            if nd < dist.get(v, math.inf):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    return None


def test_graph_counts(graph):
    assert len(graph.nodes) == 105
    assert len(graph.edges) == 142
    assert len(graph.venues) == 22
    assert sum(n.kind == "cikis" for n in graph.nodes.values()) == 2
    assert len(graph.bridges) == 3
    assert {b.name for b in graph.bridges} == {"Üst köprü", "Alt otoyol (batı)", "Alt otoyol (doğu)"}


def test_original_file_repairs_cleanly():
    orig = ROOT / "data" / "city_graph.orig.json"
    if not orig.exists():
        pytest.skip("yedek yok")
    fixed, issues = check_and_repair(json.loads(orig.read_text(encoding="utf-8")))
    assert issues
    assert check_and_repair(fixed)[1] == []


def test_edge_lengths_admissible(graph):
    # A* sezgiseli (düz mesafe) kenar uzunluğunu aşmamalı
    for e in graph.edges:
        assert e.length + 1e-6 >= math.dist(graph.pos(e.a), graph.pos(e.b)) - 0.5


def test_astar_matches_dijkstra(graph):
    rng = random.Random(1)
    ids = list(graph.nodes)
    for _ in range(300):
        s, t = rng.sample(ids, 2)
        p = astar(graph, s, t)
        d = dijkstra(graph, s, t)
        assert (p is None) == (d is None)
        if p:
            assert p[0] == s and p[-1] == t
            assert path_length(graph, p) == pytest.approx(d)


def _crosses(graph, path, edge_ids):
    return any(graph.edge_between(path[i], path[i + 1]).id in edge_ids for i in range(len(path) - 1))


def test_bridge_closing_reroutes(graph):
    a = graph.venue_by_name["Otel"].node
    b = graph.venue_by_name["Merkez bankası"].node
    upper = next(i for i, g in enumerate(graph.bridges) if g.name == "Üst köprü")
    upper_edges = set(graph.bridges[upper].edge_ids)

    open_path = astar(graph, a, b)
    assert _crosses(graph, open_path, upper_edges)  # en kısa yol üst köprüden

    graph.set_bridge_closed(upper, True)
    alt = astar(graph, a, b)
    assert alt is not None and not _crosses(graph, alt, upper_edges)
    assert path_length(graph, alt) > path_length(graph, open_path)

    graph.toggle_all_bridges()
    assert all(g.closed for g in graph.bridges)
    assert astar(graph, a, b) is None  # adalar arası geçit kalmadı


def test_world_runs_and_is_deterministic():
    w1, w2 = World(seed=7), World(seed=7)
    w1.run(120)
    w2.run(120)
    assert [(a.x, a.y) for a in w1.agents] == [(a.x, a.y) for a in w2.agents]
    assert sum(a.team == "thief" for a in w1.agents) == 8
    assert sum(a.team == "police" for a in w1.agents) == 5
    # polisler hâlâ gezer; hırsızlar 2. aşamadan beri vaktinin çoğunu soygunda geçirir
    assert all(a.arrivals > 3 for a in w1.agents if a.team == "police")
    assert all(a.arrivals >= 1 for a in w1.agents)


def test_agents_stay_on_roads():
    w = World(seed=3)
    for _ in range(600):
        w.tick()
        for a in w.agents:
            if a.edge is not None:
                assert 0 <= a.s <= a.edge.geom_length + 1e-6


def test_agents_avoid_closed_bridges():
    w = World(seed=11)
    w.run(10)
    upper = next(i for i, g in enumerate(w.graph.bridges) if g.name == "Üst köprü")
    w.toggle_bridge(upper)
    closed = set(w.graph.bridges[upper].edge_ids)
    # Kapatma anında köprü üstünde olan karşıya geçmeyi bitirebilir; sonradan kimse girmemeli
    already_on = {a.id for a in w.agents if a.edge is not None and a.edge.id in closed}
    for _ in range(4000):
        w.tick()
        for a in w.agents:
            if a.edge is not None and a.edge.id in closed:
                assert a.id in already_on
            elif a.id in already_on:
                already_on.discard(a.id)


def test_core_does_not_import_pygame():
    code = "import sys; from sim.world import World; World().run(5); print('pygame' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"
