# Bayonne in 7 layers: read a city like an urban planner

**Live demo: https://bertrandxipi.github.io/bayonne-7-couches/** (FR / EN / ES, `?lang=en`)

![Seven GIS layers of Bayonne stacked in 3D](docs/preview.png)

A scrollytelling page that takes a French town apart into 7 GIS layers (relief, streets, land use, buildings in 3D,
greenery, transit, risks), stacked one by one in isometric 3D, with **open data only**. Based on the 7-layer urban
analysis method shared by @milan_janosov / Urban Design Lab.

- Bayonne in figures: 13,276 buildings, 545 km of streets (34 % pedestrian or cycle only), 517 buses a Tuesday at
  the busiest stop, about 12,550 people living inside the flood envelope.
- "The 10-minute city": streets coloured by real walking time to daily needs and frequent transit stops.
- "Whose feet are in the water?": buildings inside the flood-prone area.
- Generator: Bayonne, Biarritz, Anglet, Pau computed; comparison table; A2 vector poster and carousel downloads.

**Stack**: Vite + deck.gl · Python pipeline (`pipeline/septcouches`) that works for **any French commune from its
INSEE code**: IGN BD TOPO, Corine Land Cover, INSEE 200 m grid, Géorisques, OSM walking graph with multi-source
shortest paths (scipy), street-orientation entropy (Boeing method), dasymetric population. 14 pytest + 18 Playwright
tests including axe-core. Sources: [SOURCES.md](SOURCES.md). OSM-derived data is under ODbL.

## How it was made: human brief, AI hands

1. **The idea** came from my research feed (I keep notes on striking data-viz work). I picked it because it could be
   made *here*, for the place I live, with open data only.
2. **The brief is mine**: goal, data sources to use, deliverables, and non-negotiable rules: every number sourced or
   explicitly marked as an estimate, open data fetched anonymously, accessibility and mobile performance, tests,
   nothing published by the agent. It is kept as written in [`docs/BRIEF.fr.md`](docs/BRIEF.fr.md).
3. **A Claude Code agent ran it autonomously** in one long session, logging every choice it made on its own in
   [`RAPPORT-CLOUD.md`](RAPPORT-CLOUD.md) under "decisions to validate".
4. **Then I reviewed**: checked the figures and the rendering, kept or overturned the decisions, and decided what goes public.

The agent did hours of plumbing in one go. The taste, the constraints and the final call stay human.

Licence: code MIT; derived data ODbL / Licence Ouverte (see SOURCES.md).
