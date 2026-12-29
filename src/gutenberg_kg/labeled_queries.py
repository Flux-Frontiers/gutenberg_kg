# © 2026 Eric G. Suchanek, PhD — Flux-Frontiers · SPDX-License-Identifier: Elastic-2.0
"""Questions with a known right answer, for scoring a pack's search.

``GOLDEN_QUERIES`` in :mod:`gutenberg_kg.export_swift` records what a pack
returns, so it shows that results changed and not whether they are right. Each
question here names where its answer is: a span of diary days, or one or more
books. ``gutenkg export-swift --verify`` runs them and reports how many put a
right passage in the top results.

A label names a day or a book and never a chunk id, because chunk numbers move
when a corpus is rechunked.

The diary questions were written in December 2026 and each right day was
checked against the diary text. They are stored the way the app searches them:
the diarist's name is removed from the words and becomes the ``author`` scope
(``DiaryQuery`` in the app). The Boswell questions name Johnson, who is not the
diarist, so they keep their words and search every diary.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["LABELED_QUERIES", "LabeledQuery"]

_PEPYS = "Samuel Pepys"
_EVELYN = "John Evelyn"


@dataclass(frozen=True)
class LabeledQuery:
    """One question and where its answer is.

    :param name: A short, stable name for reports.
    :param query: The words searched.
    :param pack: The pack searched, ``"diaries"`` or ``"gutenberg"``.
    :param author: Restrict the search to this author, as the app does for a
        question that names one diarist.
    :param days: First and last right day, ``YYYY-MM-DD``, inclusive. A hit
        dated inside the span is right.
    :param paths: ``file_path`` prefixes. A hit under any of them is right.
    """

    name: str
    query: str
    pack: str = "diaries"
    author: str | None = None
    days: tuple[str, str] | None = None
    paths: tuple[str, ...] = ()


def _diary(name: str, query: str, author: str | None, first: str, last: str) -> LabeledQuery:
    return LabeledQuery(name, query, author=author, days=(first, last))


def _book(name: str, query: str, *paths: str) -> LabeledQuery:
    return LabeledQuery(name, query, pack="gutenberg", paths=paths)


# fmt: off
LABELED_QUERIES: tuple[LabeledQuery, ...] = (
    # Diary questions, first set.
    _diary("coronation", "What did see and do on the day of Charles II's coronation, and what was the date?", _PEPYS, "1661-04-23", "1661-04-23"),
    _diary("fire-pepys", "When did the Great Fire of London begin, and what did see of it?", _PEPYS, "1666-09-02", "1666-09-02"),
    _diary("medway", "When did the Dutch raid the Medway, and how did hear of it?", _PEPYS, "1667-06-10", "1667-06-14"),
    _diary("cheese", "When did bury his Parmesan cheese, and why?", _PEPYS, "1666-09-04", "1666-09-04"),
    _diary("fire-evelyn", "What did see of the Great Fire of London, and on what dates?", _EVELYN, "1666-09-02", "1666-09-07"),
    _diary("tea", "When did first drink tea?", _PEPYS, "1660-09-25", "1660-09-25"),
    _diary("harrison", "What did say about the execution of Major-General Harrison?", _PEPYS, "1660-10-13", "1660-10-13"),
    _diary("midsummer", "What did think of A Midsummer Night's Dream?", _PEPYS, "1662-09-29", "1662-09-29"),
    _diary("plague", "When did first see plague houses marked with a red cross?", _PEPYS, "1665-06-07", "1665-06-07"),
    _diary("last", "Why did stop writing his diary?", _PEPYS, "1669-05-31", "1669-05-31"),
    _diary("wig", "When did start to wear a wig?", _PEPYS, "1663-11-03", "1663-11-03"),
    _diary("frost-fair", "What did see at the frost fair on the frozen Thames?", _EVELYN, "1684-01-01", "1684-02-08"),
    _diary("evelyn-son", "How did son Richard die?", _EVELYN, "1658-01-27", "1658-01-27"),
    _diary("cromwell", "What was Oliver Cromwell's funeral like, according to ?", _EVELYN, "1658-10-22", "1658-11-22"),
    _diary("flora", "What happened when Johnson met Flora Macdonald?", None, "1773-09-12", "1773-09-13"),
    # Diary questions, second set.
    _diary("women-stage", "When did first see women act on the stage?", _PEPYS, "1661-01-03", "1661-01-03"),
    _diary("romeo", "What did think of Romeo and Juliet?", _PEPYS, "1662-03-01", "1662-03-01"),
    _diary("deb", "What happened when wife caught him with the maid Deb Willet?", _PEPYS, "1668-10-25", "1668-10-25"),
    _diary("tom-death", "How did brother Tom die?", _PEPYS, "1664-03-13", "1664-03-18"),
    _diary("dover", "What did see when King Charles landed at Dover?", _PEPYS, "1660-05-25", "1660-05-25"),
    _diary("comet", "When did see the comet?", _PEPYS, "1664-12-15", "1664-12-27"),
    _diary("coach", "When did get his own coach and horses?", _PEPYS, "1668-11-28", "1668-11-30"),
    _diary("katherine", "When did kiss the body of Queen Katherine of Valois?", _PEPYS, "1669-02-23", "1669-02-23"),
    _diary("mother", "How did learn that his mother had died?", _PEPYS, "1667-03-27", "1667-03-27"),
    _diary("transfusion", "What did hear about the experiment of transfusing blood from one dog to another?", _PEPYS, "1666-11-14", "1666-11-16"),
    _diary("lowestoft", "How did hear of the victory over the Dutch at the Battle of Lowestoft?", _PEPYS, "1665-06-08", "1665-06-08"),
    _diary("newcastle", "What did think of the Duchess of Newcastle?", _PEPYS, "1667-04-26", "1667-05-01"),
    _diary("gold", "How did dig up the gold buried in the garden at Brampton?", _PEPYS, "1667-10-10", "1667-10-11"),
    _diary("vane", "What did see at the execution of Sir Henry Vane?", _PEPYS, "1662-06-14", "1662-06-14"),
    _diary("stonehenge", "What did think of Stonehenge?", _PEPYS, "1668-06-11", "1668-06-11"),
    _diary("navy-speech", "How did his speech defending the Navy Office before the House of Commons go?", _PEPYS, "1668-03-05", "1668-03-05"),
    _diary("nell-door", "When did see Nell Gwyn standing at the door of her lodgings?", _PEPYS, "1667-05-01", "1667-05-01"),
    _diary("turner", "What did see at the hanging of Colonel Turner?", _PEPYS, "1664-01-21", "1664-01-21"),
    _diary("watch", "When did get a new watch, and what did he think of it?", _PEPYS, "1665-05-13", "1665-05-13"),
    _diary("restoration", "What did see on the day Charles II entered London at the Restoration?", _EVELYN, "1660-05-29", "1660-05-29"),
    _diary("charles-death", "How did describe the death of Charles II?", _EVELYN, "1685-02-04", "1685-02-06"),
    _diary("william-lands", "How did hear of the landing of William of Orange?", _EVELYN, "1688-11-01", "1688-11-08"),
    _diary("czar", "What did say about Peter the Great staying in his house?", _EVELYN, "1698-01-30", "1698-06-09"),
    _diary("mary-death", "How did daughter Mary die?", _EVELYN, "1685-03-07", "1685-03-16"),
    _diary("storm", "What damage did the Great Storm of 1703 do to his trees?", _EVELYN, "1703-11-21", "1703-11-27"),
    _diary("rebuild-plan", "When did present his plan for rebuilding London to the King?", _EVELYN, "1666-09-13", "1666-09-13"),
    _diary("gibbons", "How did discover the carver Grinling Gibbons?", _EVELYN, "1671-01-18", "1671-01-18"),
    _diary("monmouth", "What did write about the execution of the Duke of Monmouth?", _EVELYN, "1685-07-15", "1685-07-15"),
    _diary("iona", "What did Johnson think of Iona?", None, "1773-10-19", "1773-10-20"),
    _diary("st-andrews", "What did Johnson say at the ruins of St Andrews cathedral?", None, "1773-08-18", "1773-08-19"),
    _diary("monboddo", "What happened when Johnson met Lord Monboddo?", None, "1773-08-21", "1773-08-21"),
    _diary("buchan", "What did Johnson see at the Bullers of Buchan?", None, "1773-08-24", "1773-08-24"),
    # The golden queries that have one right place. "a dinner party with too
    # much wine in a London diary" has none and is left out.
    _book("golden-salt", "pillar of salt", "sacred-texts/The Bible (King James Version)/"),
    _book("golden-hell", "circles of Hell", "world-literature/The Divine Comedy (Cary)/", "world-literature/The Divine Comedy (Longfellow)/"),
    _book("golden-confucius", "What does Confucius say about filial piety?", "sacred-texts/The Analects of Confucius (James Legge translation)/"),
    _book("golden-whale", "the whiteness of the whale", "american-literature/Moby Dick/"),
    _diary("golden-fire", "descriptions of the Great Fire of London", None, "1666-09-02", "1666-09-07"),
    _book("golden-duty", "the categorical imperative and moral duty", "philosophy/Groundwork of the Metaphysics of Morals (Kant)/"),
    _book("golden-monster", "a monster assembled from dead body parts", "science-fiction/Frankenstein/"),
    _book("golden-time", "time travel to the distant future", "english-literature/The Time Machine/"),
    _book("golden-usher", "the fall of the House of Usher", "american-literature/The Works of Edgar Allan Poe, Volume 2 (Poe)/"),
    _book("golden-bell", "how to wire an electric bell", "audel-electric/"),
    _book("golden-island", "shipwreck on a desert island", "english-literature/Robinson Crusoe/"),
)
# fmt: on
