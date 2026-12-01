"""Literal widget previews; complete source/private values remain plain text elsewhere."""


def option_label(value):
    return value.translate(
        str.maketrans(
            {
                "[": "［",
                "]": "］",
                "<": "‹",
                ">": "›",
                "!": "！",
                "*": "＊",
                "_": "＿",
                "`": "｀",
                "~": "～",
                "#": "＃",
                "|": "｜",
                "\\": "＼",
            }
        )
    )[:240]
