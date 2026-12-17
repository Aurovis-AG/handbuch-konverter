# Anleitung für KI-Agenten: Handbuch-Wissensdatenbank

Dieser Ordner enthält Geräte-Handbücher, aufgeteilt in kleine Markdown-Dateien. Lies **nie** ganze
Ordner ein, sondern gehe so vor:

1. Lies zuerst `Handbuecher/INDEX.md`. Dort stehen alle Geräte, ihre Handbücher (Typ, Sprache) und
   die jeweils aktive Version.
2. Öffne den Index der passenden Version (`..._00_Index.md`). Er listet jedes Kapitel mit
   Zusammenfassung, Stichworten und ungefährer Länge.
3. Öffne nur die Kapitel-Dateien, die du für die Frage wirklich brauchst. Folge Querverweisen nur,
   wenn nötig.
4. Für Fehlercodes, Teilenummern, Parameter oder genaue Begriffe nutze die Volltextsuche (z. B. grep)
   im Ordner `Handbuecher/`, statt Dateien der Reihe nach zu lesen.

Regeln:

- Verwende nur Versionen mit `status: Aktiv`, ausser der Benutzer nennt ausdrücklich eine andere
  Version. Archivierte Versionen nur für Vergleiche.
- Gibt es ein Handbuch auf Deutsch und Englisch, bevorzuge die Sprache der Frage.
- Bilder sind unter dem Bild-Link als `> **Bildbeschreibung:**` beschrieben.
- Nenne in deiner Antwort immer Gerät, Handbuch, Version und Kapitel (Dateiname), aus denen die
  Information stammt. Wenn die Handbücher die Frage nicht beantworten, sage das.
- Ändere keine Dateien in diesem Ordner; sie werden vom Handbuch-Konverter erzeugt.
