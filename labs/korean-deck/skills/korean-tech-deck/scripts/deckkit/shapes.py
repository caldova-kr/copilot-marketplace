def split_name(name: str):
    """Return (slide_id, field) for generated shapes, or None for unmanaged shapes."""
    if ":" not in name:
        return None
    slide_id, field = name.split(":", 1)
    return slide_id, field


def read_fields(slide) -> list:
    """(slide_id, field, text) for every managed text shape on a slide, in shape order."""
    fields = []
    for shape in slide.shapes:
        parts = split_name(shape.name)
        if not parts or parts[1].startswith("_"):
            continue
        slide_id, field = parts
        if shape.has_table and field == "table":
            for row_index, row in enumerate(shape.table.rows):
                for column, cell in enumerate(row.cells):
                    key = f"table.header.{column}" if row_index == 0 else f"table.rows.{row_index - 1}.{column}"
                    fields.append((slide_id, key, cell.text_frame.text))
        elif shape.has_text_frame:
            fields.append((slide_id, field, shape.text_frame.text))
    return fields
