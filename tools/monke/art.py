"""Semantic material identities used by current production and review."""
MATERIALS = ["transparent", "outline", "fur.shadow", "fur.base", "fur.highlight",
             "skin.shadow", "skin.base", "skin.light", "beige", "beige.shadow",
             "steel", "yellow", "yellow.shadow", "leaf", "alert", "lens", "white", "prop.wood"]
IDS = {name: i for i, name in enumerate(MATERIALS)}
FUR_IDS = {IDS[x] for x in ("fur.shadow", "fur.base", "fur.highlight")}
