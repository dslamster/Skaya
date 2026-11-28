"""Deterministic language filter for dialogue, not an LLM or a punitive blocklist.

Known Russian stems, common English forms, mixed lookalikes and separated examples.
Word boundaries protect innocent substrings; novel euphemisms are not guaranteed.
"""
import re
import unicodedata

RESPECT_REPLY = ('Я готова помочь с интернетом SkyNet и поддерживаю диалог только в уважительном тоне. '
    'Пожалуйста, переформулируйте вопрос без грубых выражений — текущий выбор сохранён.')
SAFE_REPLY = 'Помогу разобраться с домашним интернетом SkyNet. Продолжим в уважительном тоне — ваш текущий выбор сохранён.'
_PREFIX = r'(?:(?:пере|разъ|раз|рас|подъ|под|при|про|пред|отъ|от|объ|об|до|за|изъ|из|ис|на|не|недо|по|съ|с|у|вы|въ|в|о|а)){0,3}'
_RUSSIAN = re.compile(_PREFIX + r'(?:хуй[а-яё]*|ху[еёяию][а-яё]*|[её]б(?:[аёиу][а-яё]*|е[тмш][а-яё]*|о[кч][а-яё]*|[лн][а-яё]*)?|[её]п(?:т|ан)[а-яё]*|пизд[а-яё]*)'
    r'|бля(?:[дт][а-яё]*)?|су(?:к(?:а|и|у|ой|ами|ам|ах)|ч(?:ка|ки|ку|кой|онок))'
    r'|муд(?:ак[а-яё]*|ач[а-яё]*|ил[а-яё]*)|говн[а-яё]*|залуп[а-яё]*'
    r'|хер(?:ня|ню|не|нёй|ней|ов[а-яё]*|а|у|ом|ы)?|жоп(?:а|у|е|ой|ы|ами|ный|ная|ные)')
_ENGLISH = re.compile(r'(?:mother)?fuck(?:s|ed|er|ers|ing|head|heads)?|shit(?:s|ty|ting|ted|head|heads)?'
    r'|bullshit|bitch(?:es|y|ing)?|assholes?|cunts?|blya(?:d|t|ts|ds)?|pizd(?:a|ec|ets|ez|y|et[sz])'
    r'|(?:na|za)?huy|(?:za|na)?eba(?:t|l|n)(?:y|i|yi|aya|iy|o)?')
_WORDS = re.compile(r'(?:[^\W_]|[\u0300-\u036f\u200b-\u200d\u2060\ufeff])+', re.UNICODE)
_LOOKALIKES = str.maketrans({'a':'а','b':'в','c':'с','e':'е','h':'н','k':'к','m':'м','n':'п',
    'o':'о','p':'р','t':'т','u':'и','x':'х','y':'у','0':'о','1':'и','3':'з','4':'ч','6':'б','9':'я'})
_SEPARATED = re.compile(r'(?<!\w)(?:' + '|'.join(
    r'[\s._\-\u200b-\u200d]{1,3}'.join(re.escape(char) for char in word)
    for word in ('хуй','пиздец','блядь','ебать','сука','fuck','shit')) + r')(?!\w)', re.I)
_DISPLAY_FIELDS = {'text','name','label','model','explanation','terms','summary','evidence',
    'failure_reason','next_action','note','instructions'}


def _known(word):
    value = ''.join(char for char in unicodedata.normalize('NFKC', word).casefold()
        if unicodedata.category(char) not in ('Cf','Mn'))
    if _ENGLISH.fullmatch(value):
        return True
    if re.search('[а-яё]', value):
        value = value.translate(_LOOKALIKES)
    return bool(_RUSSIAN.fullmatch(value))


def _spans(text):
    spans = [(match.start(),match.end()) for match in _WORDS.finditer(text) if _known(match[0])]
    spans += [(match.start(),match.end()) for match in _SEPARATED.finditer(text)]
    merged=[]
    for start,end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
        else:
            merged.append((start,end))
    return merged


def contains(text):
    return isinstance(text,str) and bool(_spans(text))


def mask(text):
    if not isinstance(text,str):
        return text
    for start,end in reversed(_spans(text)):
        word=text[start:end]
        letters=[index for index,char in enumerate(word) if char.isalpha()]
        if len(letters)>=2:
            a,b=letters[0],letters[-1]
            word=word[:a+1]+'*'*max(1,b-a-1)+word[b:]
        else:
            word='*'*len(word)
        text=text[:start]+word+text[end:]
    return text


def message(item):
    result=dict(item)
    text=result.get('text','')
    result['text']=SAFE_REPLY if result.get('role')=='assistant' and contains(text) else mask(text)
    return result


def display(value):
    """Human-readable fields only. IDs, addresses of links, contacts and codes stay exact."""
    if isinstance(value,list):
        return [display(item) for item in value]
    if isinstance(value,dict):
        return {key:mask(item) if key in _DISPLAY_FIELDS and isinstance(item,str) else display(item) for key,item in value.items()}
    return value
