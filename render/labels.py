"""Karakter durum etiketleri ve rekorlar (çizim tarafı; çekirdeği sadece okur)."""
from __future__ import annotations

from sim.agent import ACTING, DOWN, JAILED, MOVING, OFF_DUTY, OUT, POLICE, THIEF, WAITING, Agent
from sim.fmt import money
from sim.world import World

# renk anahtarları: render.json -> colors.state_*
DANGER, LOOT, SAFE, DIM, NORMAL, HIDDEN = "danger", "loot", "safe", "dim", "normal", "hidden"

ACT_TEXT = {"rob": "soyuyor", "vault": "kasa açıyor", "sell": "satıyor"}
INTENT_TEXT = {"rob": "soymaya", "vault": "kasaya", "sell": "satmaya", "exit": "çıkışa",
               "wander": "geziyor", "flee": "kaçıyor", "chase": "kovalıyor", "hold": "çıkışı tutmaya",
               "alarm": "alarma", "intercept": "önünü kesmeye", "patrol": "devriye",
               "heal": "iyileşmeye", "attack": "saldırıyor", "ambush": "pusu yerine",
               "pickup": "anahtara"}


def describe(world: World, a: Agent) -> tuple[str, str]:
    """Kısa durum metni ve renk anahtarı: (metin, renk)."""
    now = world.time
    plan = a.memory.get("plan") or (None,)
    if a.state == OUT:
        return ("öldü, yeniden doğuyor" if a.memory.get("dead") else "harita dışında (alışveriş)",
                DIM)
    if a.state == JAILED:
        return f"HAPİSTE {a.wait:.0f} sn", DANGER
    if a.state == DOWN:
        return f"yenildi, karakolda {a.wait:.0f} sn", DANGER
    if a.state == OFF_DUTY:
        return f"vardiya dışı {a.wait:.0f} sn", DIM
    if a.concealed:
        return "PUSUDA", HIDDEN
    foes = [p for p in world.hostile_pairs if a.id in p]
    if plan[0] == "attack" and foes:
        return f"saldırıyor: {world.agent(plan[1]).name}", DANGER
    if a.state == ACTING and a.activity is not None:
        act = a.activity
        return f"{ACT_TEXT[act.kind]}: {act.venue} %{act.progress * 100:.0f}", LOOT
    if a.in_combat(now):
        return "ÇATIŞMADA", DANGER
    if a.state == MOVING and plan[0] == "flee":
        return "kaçıyor", DANGER
    if a.team == POLICE and plan[0] == "chase":
        return f"kovalıyor: {world.agent(plan[1]).name}", DANGER
    if a.state == MOVING:
        goal = world.graph.venue_by_node.get(a.goal) if a.goal is not None else None
        word = INTENT_TEXT.get(a.intent, "yolda")
        if a.intent == "exit":
            return "çıkışa gidiyor", SAFE
        if a.intent == "sell":
            return f"satmaya: {goal.name if goal else '?'}", SAFE
        if goal is not None:
            return f"{word}: {goal.name}", NORMAL
        return word, NORMAL
    if a.state == WAITING:
        label = a.memory.get("plan_label")
        if a.team == POLICE and plan[0] == "hold":
            return "çıkışı tutuyor", NORMAL
        return ("bekliyor" if not label else label[:22]), DIM
    return "karar veriyor", DIM


def records(world: World) -> list[tuple[str, str]]:
    """(başlık, değer) listesi."""
    out = []
    r = world.records
    thieves = world.thieves()
    cops = [a for a in world.agents if a.team == POLICE]

    def clock(t):
        return f"{int(t // 60):02d}:{int(t % 60):02d}"

    out.append(("Level 2'ye ilk", f"{r['first_level2'][0]} ({clock(r['first_level2'][1])})"
                if "first_level2" in r else "—"))
    out.append(("Level 3'e ilk", f"{r['first_max_level'][0]} ({clock(r['first_max_level'][1])})"
                if "first_max_level" in r else "—"))
    out.append(("En büyük tek çıkış", f"{r['biggest_exit'][0]} {money(r['biggest_exit'][1])}"
                if "biggest_exit" in r else "—"))
    out.append(("İlk banka/galeri", f"{r['first_legendary'][0]} ({r['first_legendary'][1]})"
                if "first_legendary" in r else "—"))

    def top(agents, key, fmt):
        best = max(agents, key=lambda a: (key(a), -a.id), default=None)
        return fmt(best) if best is not None and key(best) > 0 else "—"

    out.append(("En çok öldüren", top(thieves, lambda a: a.inv.kills, lambda a: f"{a.name} ({a.inv.kills})")))
    out.append(("En çok tutuklanan", top(thieves, lambda a: a.inv.arrested,
                                         lambda a: f"{a.name} ({a.inv.arrested})")))
    out.append(("En çok pusu", top(thieves, lambda a: a.inv.ambushes, lambda a: f"{a.name} ({a.inv.ambushes})")))
    out.append(("En çok tutuklayan", top(cops, lambda a: a.inv.arrests, lambda a: f"{a.name} ({a.inv.arrests})")))
    return out
