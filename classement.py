#!/usr/bin/env python3
"""
classement.py

Script interactif pour créer un classement de joueurs de foot.
Comportement mis à jour :
- Plus de possibilité de nul (un duel a toujours un vainqueur)
- Nouveau mode adaptatif : après un échauffement, les duels comparent préférentiellement
  des joueurs ayant des cotes proches (Elo) pour affiner le classement rapidement.
- Interdiction qu'un joueur apparaisse dans deux duels consécutifs lorsque possible.
- Suppression de la possibilité pour l'utilisateur d'arrêter le classement via un choix dans les duels.
- Validation automatique des entrées numériques et affichage des noms en gras dans la console.

Usage :
    python classement.py

"""

from __future__ import annotations
import random
import csv
import sys
from typing import List, Dict, Tuple, Optional
from pathlib import Path

CSV_TOP100 = Path(__file__).resolve().parent / "players_top100.csv"

# Terminal formatting (ANSI bold). On Windows PowerShell modern, ANSI is généralement supporté.
BOLD = '\033[1m'
RESET = '\033[0m'


def fmt_bold(text: str) -> str:
    return f"{BOLD}{text}{RESET}"


def input_int(prompt: str, default: Optional[int] = None, min_val: Optional[int] = None, max_val: Optional[int] = None) -> int:
    """Demande un entier à l'utilisateur, boucle jusqu'à une valeur valide.
    Affiche une validation automatique (confirmation) une fois la saisie acceptée.
    """
    while True:
        s = input(prompt).strip()
        if s == "" and default is not None:
            val = default
            print(f"Valeur par défaut utilisée : {val}")
            return val
        # allow negative? we accept ints with optional leading -
        try:
            val = int(s)
        except Exception:
            print("Entrée invalide : entrez un entier (ex: 200).")
            continue
        if min_val is not None and val < min_val:
            print(f"La valeur doit être >= {min_val}.")
            continue
        if max_val is not None and val > max_val:
            print(f"La valeur doit être <= {max_val}.")
            continue
        print(f"Valeur enregistrée : {val}")
        return val


def ask_players() -> List[str]:
    # Si le CSV top100 existe, proposer de l'utiliser
    if CSV_TOP100.exists():
        use = input(f"Un fichier '{CSV_TOP100.name}' a été trouvé. Voulez-vous l'utiliser ? (o/N): ").strip().lower()
        if use == 'o':
            try:
                with CSV_TOP100.open('r', encoding='utf-8') as f:
                    reader = csv.reader(f)
                    players = []
                    # gérer header si présent
                    for row in reader:
                        if not row:
                            continue
                        if row[0].lower() in ('rank', 'rang'):
                            continue
                        # row peut être [rank, name] ou [name]
                        if len(row) >= 2 and row[0].strip().isdigit():
                            players.append(row[1].strip())
                        else:
                            players.append(row[0].strip())
                if players:
                    print(f"Chargé {len(players)} joueurs depuis {CSV_TOP100.name}.")
                    return players
            except Exception as e:
                print(f"Erreur en lisant {CSV_TOP100.name} : {e}")
                # fallback à la saisie manuelle

    print("Entrez les noms des joueurs (une par ligne). Laissez vide pour terminer.")
    players: List[str] = []
    while True:
        name = input(f"Joueur #{len(players)+1}: ").strip()
        if name == "":
            break
        if name in players:
            print("Ce joueur a déjà été ajouté. Entrez un autre nom.")
            continue
        players.append(name)
    if len(players) < 2:
        print("Il faut au moins 2 joueurs pour faire un classement. Exemple par défaut utilisé.")
        players = ["Joueur A", "Joueur B", "Joueur C"]
    return players


def choose_mode(num_players: int) -> Tuple[str, int]:
    print("\nMode de comparaison :")
    print("1) Toutes les paires (round-robin) — chaque paire une fois")
    print("2) Échantillonnage aléatoire — nombre de duels à exécuter")
    print("3) Mode adaptatif (meilleur compromis précision/effort) — nombre de duels à exécuter")
    while True:
        mode = input("Choix (1/2/3) [3]: ").strip() or "3"
        if mode not in ("1", "2", "3"):
            print("Choix invalide, entrez 1, 2 ou 3.")
            continue
        if mode == "1":
            total_pairs = num_players * (num_players - 1) // 2
            return ("round-robin", total_pairs)
        # mode == "2" or "3"
        val = input_int("Combien de duels voulez-vous effectuer ? (ex: 500) [200]: ", default=200, min_val=1)
        return ("adaptive" if mode == "3" else "random", val)


def make_pairs_round_robin(players: List[str]) -> List[Tuple[int, int]]:
    pairs = []
    n = len(players)
    for i in range(n):
        for j in range(i + 1, n):
            pairs.append((i, j))
    return pairs


def reorder_pairs_no_consecutive(pairs: List[Tuple[int, int]], n_players: int) -> List[Tuple[int, int]]:
    """Réordonne les paires pour éviter que le même joueur apparaisse deux fois de suite quand c'est possible."""
    remaining = pairs.copy()
    result: List[Tuple[int, int]] = []
    last_players = set()
    # Greedy: à chaque étape prendre la première paire ne contenant pas last_players
    while remaining:
        found_index = None
        for idx, pair in enumerate(remaining):
            if not (set(pair) & last_players):
                found_index = idx
                break
        if found_index is None:
            # aucun pair sans chevauchement trouvé, prendre la première (impossible d'éviter)
            pair = remaining.pop(0)
        else:
            pair = remaining.pop(found_index)
        result.append(pair)
        last_players = set(pair)
        # optimisation: si n_players <=2 impossible d'éviter; break not needed
    return result


def make_random_pairs(players: List[str], count: int) -> List[Tuple[int, int]]:
    n = len(players)
    pairs = []
    for _ in range(count):
        i, j = random.sample(range(n), 2)
        if i > j:
            i, j = j, i
        pairs.append((i, j))
    return pairs


def ask_duel(p1: str, p2: str) -> int:
    """Retourne 0 si p1 gagne, 1 si p2 gagne. (Pas de nul, pas d'annulation)"""
    p1b = fmt_bold(p1)
    p2b = fmt_bold(p2)
    prompt = f"Qui est meilleur ?\n 1) {p1b}\n 2) {p2b}\nChoix (1/2): "
    while True:
        resp = input(prompt).strip()
        if resp == "1":
            print(f"Choix enregistré : {p1}")
            return 0
        if resp == "2":
            print(f"Choix enregistré : {p2}")
            return 1
        print("Réponse invalide. Entrez 1 ou 2.")


# Elo utilities
def elo_expected(r_a: float, r_b: float) -> float:
    return 1.0 / (1.0 + 10 ** ((r_b - r_a) / 400.0))


def elo_update(r_a: float, r_b: float, score_a: float, k: float = 32.0) -> Tuple[float, float]:
    exp_a = elo_expected(r_a, r_b)
    exp_b = 1.0 - exp_a
    new_a = r_a + k * (score_a - exp_a)
    new_b = r_b + k * ((1.0 - score_a) - exp_b)
    return new_a, new_b


def run_comparisons_pairlist(players: List[str], pairs: List[Tuple[int, int]]) -> Tuple[Dict[int, float], Dict[int, float]]:
    # Uses Elo rating to update provisional ranking; no draw allowed.
    n = len(players)
    ratings: Dict[int, float] = {i: 1500.0 for i in range(n)}
    scores: Dict[int, float] = {i: 0.0 for i in range(n)}
    # try to reorder pairs to avoid consecutive same player
    ordered_pairs = reorder_pairs_no_consecutive(pairs, n)
    comparisons_done = 0
    last_players = set()
    for a, b in ordered_pairs:
        # if possible, ensure this pair doesn't reuse last players (should be satisfied by reorder)
        if last_players and (set((a, b)) & last_players):
            # as fallback, just continue (we already tried to avoid)
            pass
        p1 = players[a]
        p2 = players[b]
        print(f"\nDuel {comparisons_done+1}/{len(ordered_pairs)} : {fmt_bold(p1)} VS {fmt_bold(p2)}")
        res = ask_duel(p1, p2)
        if res == 0:
            # p1 wins
            scores[a] += 1.0
            score_a = 1.0
        else:
            scores[b] += 1.0
            score_a = 0.0
        # update elo
        r_a, r_b = ratings[a], ratings[b]
        new_a, new_b = elo_update(r_a, r_b, score_a)
        ratings[a], ratings[b] = new_a, new_b
        comparisons_done += 1
        last_players = {a, b}
    print(f"\nComparaisons effectuées : {comparisons_done}")
    return scores, ratings


def run_comparisons_dynamic(players: List[str], total_duels: int, adaptive: bool = True) -> Tuple[Dict[int, float], Dict[int, float]]:
    n = len(players)
    ratings: Dict[int, float] = {i: 1500.0 for i in range(n)}
    scores: Dict[int, float] = {i: 0.0 for i in range(n)}
    pair_counts: Dict[Tuple[int, int], int] = {}

    warmup = min(max(10, n), total_duels // 10 if total_duels >= 10 else n)
    comparisons_done = 0
    last_players = set()

    for round_idx in range(total_duels):
        # choose pair
        a = b = None
        attempts = 0
        if round_idx < warmup or not adaptive:
            # random pair for warmup or if not adaptive
            while attempts < 50:
                i, j = random.sample(range(n), 2)
                pair = (min(i, j), max(i, j))
                if not last_players or not (set(pair) & last_players) or n <= 2:
                    a, b = pair
                    break
                attempts += 1
            if a is None:
                # fallback if couldn't find in attempts
                i, j = random.sample(range(n), 2)
                a, b = (min(i, j), max(i, j))
        else:
            # adaptive: find best adjacent pair by rating without repeating last players
            sorted_by_rating = sorted(range(n), key=lambda i: ratings[i])
            best_pair = None
            best_count = None
            for i in range(n - 1):
                a_idx = sorted_by_rating[i]
                b_idx = sorted_by_rating[i + 1]
                pair = (min(a_idx, b_idx), max(a_idx, b_idx))
                if last_players and (set(pair) & last_players):
                    continue
                cnt = pair_counts.get(pair, 0)
                if best_pair is None or cnt < best_count:
                    best_pair = pair
                    best_count = cnt
            if best_pair is None:
                # try relaxed selection allowing pairs not adjacent
                for i in range(n):
                    for j in range(i + 1, n):
                        pair = (i, j)
                        if last_players and (set(pair) & last_players):
                            continue
                        cnt = pair_counts.get(pair, 0)
                        if best_pair is None or cnt < best_count:
                            best_pair = pair
                            best_count = cnt
            if best_pair is None:
                # fallback to random
                i, j = random.sample(range(n), 2)
                a, b = (min(i, j), max(i, j))
            else:
                a, b = best_pair

        # increment pair_counts
        pair = (min(a, b), max(a, b))
        pair_counts[pair] = pair_counts.get(pair, 0) + 1

        p1 = players[a]
        p2 = players[b]
        print(f"\nDuel {comparisons_done+1}/{total_duels} : {fmt_bold(p1)} VS {fmt_bold(p2)}")
        res = ask_duel(p1, p2)
        if res == 0:
            scores[a] += 1.0
            score_a = 1.0
        else:
            scores[b] += 1.0
            score_a = 0.0
        # update elo
        r_a, r_b = ratings[a], ratings[b]
        new_a, new_b = elo_update(r_a, r_b, score_a)
        ratings[a], ratings[b] = new_a, new_b

        comparisons_done += 1
        last_players = {a, b}
    print(f"\nComparaisons effectuées : {comparisons_done}")
    return scores, ratings


def show_ranking(players: List[str], scores: Dict[int, float], ratings: Optional[Dict[int, float]] = None) -> None:
    if ratings:
        ranked = sorted(range(len(players)), key=lambda i: (-ratings[i], -scores[i], players[i]))
        print("\n=== Classement final (trié par Elo) ===")
        print(f"{'Rang':<5}{'Elo':<8}{'Score':<8}{'Joueur'}")
        for rank, idx in enumerate(ranked, start=1):
            print(f"{rank:<5}{ratings[idx]:<8.1f}{scores[idx]:<8.1f}{fmt_bold(players[idx])}")
    else:
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], players[kv[0]]))
        print("\n=== Classement final ===")
        print(f"{'Rang':<5}{'Score':<8}{'Joueur'}")
        for rank, (idx, score) in enumerate(ranked, start=1):
            print(f"{rank:<5}{score:<8.1f}{fmt_bold(players[idx])}")


def save_csv(players: List[str], scores: Dict[int, float], ratings: Optional[Dict[int, float]] = None) -> None:
    fname = input("Nom du fichier CSV à enregistrer (ex: classement.csv) [entrée pour annuler]: ").strip()
    if fname == "":
        print("Enregistrement annulé.")
        return
    if ratings:
        ranked = sorted(range(len(players)), key=lambda i: (-ratings[i], -scores[i], players[i]))
    else:
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], players[kv[0]]))
        ranked = [idx for idx, _ in ranked]
    try:
        with open(fname, "w", newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            if ratings:
                writer.writerow(["rang", "elo", "score", "joueur"])
                for rank, idx in enumerate(ranked, start=1):
                    writer.writerow([rank, f"{ratings[idx]:.1f}", f"{scores[idx]:.1f}", players[idx]])
            else:
                writer.writerow(["rang", "score", "joueur"])
                for rank, idx in enumerate(ranked, start=1):
                    writer.writerow([rank, f"{scores[idx]:.1f}", players[idx]])
        print(f"Classement sauvegardé dans {fname}")
    except Exception as e:
        print(f"Erreur lors de l'enregistrement : {e}")


def main() -> None:
    print("=== Création d'un classement par duels entre joueurs ===")
    players = ask_players()
    mode, count = choose_mode(len(players))

    if mode == "round-robin":
        pairs = make_pairs_round_robin(players)
        # run pairlist comparisons with Elo updates
        scores, ratings = run_comparisons_pairlist(players, pairs)
    elif mode == "random":
        scores, ratings = run_comparisons_dynamic(players, count, adaptive=False)
    else:  # adaptive
        scores, ratings = run_comparisons_dynamic(players, count, adaptive=True)

    show_ranking(players, scores, ratings)

    if input("Voulez-vous sauvegarder le classement ? (o/N): ").strip().lower() == 'o':
        save_csv(players, scores, ratings)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrompu par l'utilisateur. Fin.")
        try:
            sys.exit(0)
        except SystemExit:
            pass

