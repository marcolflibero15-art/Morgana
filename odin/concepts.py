def extract_concepts(text: str):

    text = text.lower()

    concepts = []

    # 🐾 animali
    if "gatto" in text or "gatti" in text:
        concepts.append("cat_preference")

    if "cane" in text or "cani" in text:
        concepts.append("dog_preference")

    # 🙂 sentiment
    if "mi piace" in text:
        concepts.append("positive_sentiment")

    if "odio" in text:
        concepts.append("negative_sentiment")

    # 🧠 intenzioni
    if "voglio" in text:
        concepts.append("desire")

    if "ricorda" in text:
        concepts.append("memory_flag")

    if "importante" in text:
        concepts.append("important_memory")

    return concepts