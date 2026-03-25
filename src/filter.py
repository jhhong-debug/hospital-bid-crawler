def filter_by_keywords(articles, keywords):
    matched = []
    for article in articles:
        title = article.get("title", "")
        matched_keyword = find_keyword(title, keywords)
        if matched_keyword:
            article["matched_keyword"] = matched_keyword
            matched.append(article)
    return matched


def find_keyword(title, keywords):
    for keyword in keywords:
        if keyword in title:
            return keyword
    return None
