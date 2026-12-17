"""Configuration and rendering, kept separate from retrieval and interpretation."""
from dataclasses import dataclass
from pathlib import Path
import copy
import json
import yaml
from .config import ROOT

class ConfigError(ValueError):
    pass

@dataclass(frozen=True)
class AssistantConfig:
    persona: str = 'warm_helpful'
    language: str = 'en'
    verbosity: str = 'detailed'
    max_results: int = 3
    currency: str = 'INR'
    show_reasoning: bool = True


def load_assistant_config(path=None):
    path = Path(path) if path is not None else ROOT / 'assistant_config.yaml'
    if not path.exists():
        raise ConfigError(f'Configuration file not found: {path}')
    try:
        with path.open(encoding='utf-8') as stream:
            data = yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f'Unable to read configuration: {exc}') from exc
    if not isinstance(data, dict):
        raise ConfigError('Configuration must be a YAML mapping.')
    allowed = set(AssistantConfig.__dataclass_fields__)
    if set(data) - allowed:
        raise ConfigError('Unknown configuration keys: ' + ', '.join(sorted(map(str, set(data) - allowed))))
    values = dict(vars(AssistantConfig()))
    values.update(data)
    choices = {'persona': ('warm_helpful', 'brisk_minimal'), 'language': ('en', 'hi', 'hinglish'), 'verbosity': ('detailed', 'normal', 'terse'), 'currency': ('INR',)}
    for name, options in choices.items():
        if not isinstance(values[name], str) or values[name] not in options:
            raise ConfigError(f"{name} must be one of: {', '.join(options)}")
    if type(values['max_results']) is not int or values['max_results'] < 1:
        raise ConfigError('max_results must be a positive integer.')
    if type(values['show_reasoning']) is not bool:
        raise ConfigError('show_reasoning must be true or false.')
    return AssistantConfig(**values)

# Translations only cover application-authored text. Source facts and model-authored
# clarification questions are shown unchanged.
TEXT = {
 'en': {'warm': 'I’m happy to help.', 'brisk': 'Here’s what I found.', 'warm_short':'Sure.', 'brisk_short':'Result:', 'detail':'Here are the verified details.', 'normal':'Details:', 'terse':'', 'understood':'Understood', 'empty':'No available variant satisfies all verified constraints.', 'stock':'stock', 'options':'options', 'source':'Source', 'version':'version', 'article_body':'Article body', 'help_note':'Policy excerpt (original English):', 'order':'I can’t access your order status. Contact support at help@nushop.in or via chat in My Orders.', 'unknown':'The available help articles do not answer that question. Contact support at help@nushop.in or via chat in My Orders.', 'other':'I can help you find clothing or answer questions about store policies.'},
 'hi': {'warm':'मुझे आपकी मदद करके खुशी होगी।', 'brisk':'यह जानकारी मिली है।', 'warm_short':'ज़रूर।', 'brisk_short':'परिणाम:', 'detail':'सत्यापित विवरण नीचे हैं।', 'normal':'विवरण:', 'terse':'', 'understood':'समझे गए विकल्प', 'empty':'सत्यापित शर्तों से मेल खाता कोई उपलब्ध विकल्प नहीं मिला।', 'stock':'स्टॉक', 'options':'विकल्प', 'source':'स्रोत', 'version':'संस्करण', 'article_body':'लेख का मुख्य भाग', 'help_note':'नीति का अंश (मूल अंग्रेज़ी):', 'order':'मैं आपके ऑर्डर की स्थिति नहीं देख सकता। मदद के लिए help@nushop.in पर लिखें या My Orders में चैट करें।', 'unknown':'उपलब्ध सहायता लेखों में इसका उत्तर नहीं है। मदद के लिए help@nushop.in पर लिखें या My Orders में चैट करें।', 'other':'मैं कपड़े खोजने या स्टोर की नीतियों से जुड़े सवालों में मदद कर सकता हूँ।'},
 'hinglish': {'warm':'Aapki madad karke khushi hogi.', 'brisk':'Yeh jaankari mili hai.', 'warm_short':'Zaroor.', 'brisk_short':'Result:', 'detail':'Verified details neeche hain.', 'normal':'Details:', 'terse':'', 'understood':'Samjhi gayi conditions', 'empty':'Sabhi verified conditions se match karta koi available variant nahi mila.', 'stock':'stock', 'options':'options', 'source':'Source', 'version':'version', 'article_body':'Article body', 'help_note':'Policy excerpt (original English):', 'order':'Main aapke order ka status nahi dekh sakta. Madad ke liye help@nushop.in par likhein ya My Orders mein chat karein.', 'unknown':'Available help articles mein iska jawab nahi hai. Madad ke liye help@nushop.in par likhein ya My Orders mein chat karein.', 'other':'Main kapde dhoondhne ya store policies ke sawalon mein madad kar sakta hoon.'}
}

def present_json(result, config):
    """Return a detached, display-limited result without changing canonical facts."""
    output = copy.deepcopy(result)
    if output['type'] == 'product':
        output['results'] = output['results'][:config.max_results]
    return output


def render(result, config):
    result = present_json(result, config)
    t = TEXT[config.language]
    lines = []
    tone = 'warm' if config.persona == 'warm_helpful' else 'brisk'
    lines.append(t[tone + '_short' if config.verbosity == 'terse' else tone])
    if config.verbosity == 'detailed' and result['type'] == 'product' and result['results']:
        lines.append(t['detail'])
    elif config.verbosity == 'normal' and result['type'] == 'product' and result['results']:
        lines.append(t['normal'])
    if result['type'] == 'product':
        if config.show_reasoning:
            lines.append(t['understood'] + ': ' + json.dumps(result['understood'], ensure_ascii=False))
        if not result['results']:
            lines.append(t['empty'])
        for row in result['results']:
            lines.append(f"{row['title']} | {row['sku']} | ₹{row['price']:g} | {t['stock']}: {row['stock']} | {t['options']}: {json.dumps(row['variant_facts'], ensure_ascii=False)}")
    elif result['type'] == 'help':
        if config.verbosity != 'terse' or config.language != 'en':
            lines.append(t['help_note'])
        lines.append(result['answer'])
        c = result['citation']
        section = t['article_body'] if c['section'] == 'Article body' else c['section']
        lines.append(f"{t['source']}: {c['article']} — {section} ({t['version']} {c['version']})\n{c['url']}")
    elif result['type'] == 'abstain':
        # Identify existing canonical messages without altering structured output.
        lines.append(t['order'] if result['answer'].startswith('I can’t access your order status.') else t['unknown'])
    elif result['type'] == 'other':
        lines.append(t['other'])
    else:
        lines.append(result['answer'])
    return '\n'.join(lines)
