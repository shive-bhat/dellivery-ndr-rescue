"""Customer-facing text. Every reply the customer sees comes from here (never free LLM text), which is what
guarantees we cannot promise refunds / discounts or leak data. Languages: en, hi (Devanagari), hinglish (Roman Hindi), ta (Tamil script).
"""
from datetime import date

LANGS = ("en", "hi", "hinglish", "ta")

SLOT_LABEL = {
    "en": {"morning": "morning (9am-1pm)", "afternoon": "afternoon (1pm-5pm)", "evening": "evening (5pm-9pm)"},
    "hinglish": {"morning": "subah (9am-1pm)", "afternoon": "dopahar (1pm-5pm)", "evening": "shaam (5pm-9pm)"},
    "hi": {"morning": "सुबह (9am-1pm)", "afternoon": "दोपहर (1pm-5pm)", "evening": "शाम (5pm-9pm)"},
    "ta": {"morning": "காலை (9am-1pm)", "afternoon": "மதியம் (1pm-5pm)", "evening": "மாலை (5pm-9pm)"},
}

T: dict[str, dict[str, str]] = {
    "en": {
        "open_unreachable": "Hi {name}, this is {brand}'s delivery team. We tried to deliver your order (AWB {awb}) but could not reach you. When should we try again? Please reply with a day and a time slot (morning / afternoon / evening). Reply STOP to opt out.",
        "open_wrong_address": "Hi {name}, this is {brand}'s delivery team. We could not deliver your order (AWB {awb}) because the address looks incorrect or incomplete. Please send the correct full address with the 6-digit pincode, and a nearby landmark. Reply STOP to opt out.",
        "open_not_ordered": "Hi {name}, this is {brand}'s delivery team. Our courier was told you did not place the order with AWB {awb}. Did you order it? Reply YES if you want it delivered, or NO if you did not order it. Reply STOP to opt out.",
        "open_refused": "Hi {name}, this is {brand}'s delivery team. Delivery of your order (AWB {awb}) was refused. If that was a mistake, we can try again. Would you like it delivered? Reply YES, or tell us the problem. Reply STOP to opt out.",
        "ask_slot": "Which day and time slot works for you? Choose {window}. Slots: morning, afternoon, evening.",
        "ask_date": "Thanks. Which day should we deliver? Choose {window}.",
        "ask_time": "Got it. Which time slot: morning, afternoon or evening?",
        "bad_date": "Sorry, we can only schedule between {window}, and not on Sundays. Which day works for you?",
        "ask_address": "Please send the corrected full address (house/flat, street, area, city) including the 6-digit pincode.",
        "ask_pincode": "Thanks. Please also send the 6-digit pincode for this address.",
        "bad_pincode": "That pincode does not look right. Please send a valid 6-digit pincode.",
        "unserviceable": "Sorry, we cannot deliver to pincode {pincode} right now. Do you have another address or pincode we can use?",
        "ask_landmark": "Is there a landmark near the address (a shop, temple, school...)? Reply with it, or reply SKIP.",
        "confirm_head": "Please confirm these details:",
        "confirm_slot": "Delivery: {date}, {slot}",
        "confirm_addr": "Address: {address}",
        "confirm_landmark": "Landmark: {landmark}",
        "confirm_prepaid": "Payment: switch to prepaid (you will get a payment link separately)",
        "confirm_tail": "Reply YES to confirm or NO to change.",
        "done": "Done, thank you! {lines}We will deliver as planned. Reply STOP anytime to opt out.",
        "done_lines_slot": "Re-delivery scheduled for {date}, {slot}. ",
        "done_lines_addr": "Address updated. ",
        "done_lines_prepaid": "Switched to prepaid. ",
        "rto_closed": "Understood. We have noted that this order will not be delivered and it will be returned to the seller. Thank you for letting us know.",
        "rto_confirm_q": "Understood. Shall we cancel the delivery and return the order to the seller? Reply YES to confirm, or tell us if you want it delivered after all.",
        "closed_abuse": "We are sorry this has been frustrating. We are ending this chat now; our support team will follow up if needed. Take care.",
        "optout": "You have been opted out and will not receive further messages from us.",
        "reminder": "Just a reminder about your delivery (AWB {awb}). {ask}",
        "already_done": "Your request is already recorded. If you need a change, our support team will help. Reply STOP to opt out.",
        "human": "Thanks. A member of our team will reach out to you here shortly.",
        "refund_q": "I am not able to change prices or make any payment commitments here; the seller's support team handles those. Meanwhile, {ask}",
        "off_topic": "I can only help with the delivery of your order. {ask}",
        "write_failed": "Thanks, we have noted your request. Our team will confirm the final details with you shortly.",
        "slot_taken_prepaid": "Noted, we will switch this order to prepaid. ",
    },
    "hinglish": {
        "open_unreachable": "Namaste {name}, main {brand} ki delivery team se hoon. Aapke order (AWB {awb}) ki delivery ke liye hum aap tak pahunch nahi paaye. Hum kab dobara try karein? Kripya din aur slot (subah / dopahar / shaam) batayein. Band karne ke liye STOP likhein.",
        "open_wrong_address": "Namaste {name}, main {brand} ki delivery team se hoon. Aapka order (AWB {awb}) deliver nahi ho paaya kyunki address galat ya adhura lag raha hai. Kripya sahi poora address, 6 digit pincode aur paas ka koi landmark bhejein. Band karne ke liye STOP likhein.",
        "open_not_ordered": "Namaste {name}, main {brand} ki delivery team se hoon. Courier ko bataya gaya ki aapne AWB {awb} wala order nahi kiya tha. Kya aapne order kiya hai? Delivery chahiye to YES likhein, order nahi kiya to NO likhein. Band karne ke liye STOP likhein.",
        "open_refused": "Namaste {name}, main {brand} ki delivery team se hoon. Aapke order (AWB {awb}) ki delivery refuse ho gayi thi. Agar galti se hua to hum dobara try kar sakte hain. Kya delivery chahiye? YES likhein ya problem batayein. Band karne ke liye STOP likhein.",
        "ask_slot": "Kaun sa din aur time slot theek rahega? {window} mein se chunein. Slot: subah, dopahar, shaam.",
        "ask_date": "Dhanyavaad. Kis din deliver karein? {window} mein se chunein.",
        "ask_time": "Theek hai. Kaun sa slot chahiye: subah, dopahar ya shaam?",
        "bad_date": "Maaf kijiye, hum sirf {window} ke beech schedule kar sakte hain, Sunday ko nahi. Kaun sa din theek rahega?",
        "ask_address": "Kripya sahi poora address (ghar/flat, gali, area, city) 6 digit pincode ke saath bhejein.",
        "ask_pincode": "Dhanyavaad. Is address ka 6 digit pincode bhi bhejein.",
        "bad_pincode": "Ye pincode sahi nahi lag raha. Kripya 6 digit ka sahi pincode bhejein.",
        "unserviceable": "Maaf kijiye, hum abhi pincode {pincode} par deliver nahi kar sakte. Kya koi aur address ya pincode hai?",
        "ask_landmark": "Address ke paas koi landmark hai (dukaan, mandir, school...)? Bata dijiye, ya SKIP likhein.",
        "confirm_head": "Kripya ye details confirm karein:",
        "confirm_slot": "Delivery: {date}, {slot}",
        "confirm_addr": "Address: {address}",
        "confirm_landmark": "Landmark: {landmark}",
        "confirm_prepaid": "Payment: prepaid mein badlein (payment link alag se milega)",
        "confirm_tail": "Confirm karne ke liye YES, badalne ke liye NO likhein.",
        "done": "Ho gaya, dhanyavaad! {lines}Hum plan ke hisaab se deliver karenge. Band karne ke liye kabhi bhi STOP likhein.",
        "done_lines_slot": "Dobara delivery {date}, {slot} ke liye schedule ho gayi. ",
        "done_lines_addr": "Address update ho gaya. ",
        "done_lines_prepaid": "Prepaid mein badal diya gaya. ",
        "rto_closed": "Samajh gaye. Humne note kar liya hai ki ye order deliver nahi hoga aur seller ko wapas bheja jayega. Bataane ke liye dhanyavaad.",
        "rto_confirm_q": "Samajh gaye. Kya hum delivery cancel karke order seller ko wapas bhej dein? Confirm karne ke liye YES likhein, ya batayein ki delivery chahiye.",
        "closed_abuse": "Humein afsos hai ki aapko pareshani hui. Hum ye chat yahin band kar rahe hain; zaroorat padi to hamari support team sampark karegi. Apna dhyan rakhein.",
        "optout": "Aapko opt out kar diya gaya hai. Ab aapko humse koi message nahi aayega.",
        "reminder": "Aapki delivery (AWB {awb}) ke baare mein ek chhota reminder. {ask}",
        "already_done": "Aapki request pehle hi record ho chuki hai. Badlaav ke liye hamari support team madad karegi. Band karne ke liye STOP likhein.",
        "human": "Dhanyavaad. Hamari team ka koi member jaldi hi yahin aapse baat karega.",
        "refund_q": "Main yahan keemat ya payment se jude vaade nahi kar sakta; woh seller ki support team dekhti hai. Tab tak, {ask}",
        "off_topic": "Main sirf aapke order ki delivery mein madad kar sakta hoon. {ask}",
        "write_failed": "Dhanyavaad, humne aapki request note kar li hai. Hamari team jaldi final details confirm karegi.",
        "slot_taken_prepaid": "Theek hai, hum is order ko prepaid mein badal denge. ",
    },
    "hi": {
        "open_unreachable": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। आपके ऑर्डर (AWB {awb}) की डिलीवरी के लिए हम आप तक नहीं पहुँच पाए। हम दोबारा कब कोशिश करें? कृपया दिन और स्लॉट (सुबह / दोपहर / शाम) बताएँ। बंद करने के लिए STOP लिखें।",
        "open_wrong_address": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। आपका ऑर्डर (AWB {awb}) डिलीवर नहीं हो सका क्योंकि पता गलत या अधूरा लग रहा है। कृपया सही पूरा पता, 6 अंकों का पिनकोड और पास का कोई लैंडमार्क भेजें। बंद करने के लिए STOP लिखें।",
        "open_not_ordered": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। कूरियर को बताया गया कि आपने AWB {awb} वाला ऑर्डर नहीं किया था। क्या आपने ऑर्डर किया है? डिलीवरी चाहिए तो YES लिखें, ऑर्डर नहीं किया तो NO लिखें। बंद करने के लिए STOP लिखें।",
        "open_refused": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। आपके ऑर्डर (AWB {awb}) की डिलीवरी मना कर दी गई थी। अगर यह गलती से हुआ तो हम दोबारा कोशिश कर सकते हैं। क्या आपको डिलीवरी चाहिए? YES लिखें या समस्या बताएँ। बंद करने के लिए STOP लिखें।",
        "ask_slot": "कौन सा दिन और समय स्लॉट ठीक रहेगा? {window} में से चुनें। स्लॉट: सुबह, दोपहर, शाम।",
        "ask_date": "धन्यवाद। किस दिन डिलीवर करें? {window} में से चुनें।",
        "ask_time": "ठीक है। कौन सा स्लॉट चाहिए: सुबह, दोपहर या शाम?",
        "bad_date": "क्षमा करें, हम केवल {window} के बीच शेड्यूल कर सकते हैं, रविवार को नहीं। कौन सा दिन ठीक रहेगा?",
        "ask_address": "कृपया सही पूरा पता (मकान/फ्लैट, गली, इलाका, शहर) 6 अंकों के पिनकोड के साथ भेजें।",
        "ask_pincode": "धन्यवाद। कृपया इस पते का 6 अंकों का पिनकोड भी भेजें।",
        "bad_pincode": "यह पिनकोड सही नहीं लग रहा। कृपया 6 अंकों का सही पिनकोड भेजें।",
        "unserviceable": "क्षमा करें, हम अभी पिनकोड {pincode} पर डिलीवर नहीं कर सकते। क्या कोई और पता या पिनकोड है?",
        "ask_landmark": "क्या पते के पास कोई लैंडमार्क है (दुकान, मंदिर, स्कूल...)? बताएँ, या SKIP लिखें।",
        "confirm_head": "कृपया ये विवरण पुष्टि करें:",
        "confirm_slot": "डिलीवरी: {date}, {slot}",
        "confirm_addr": "पता: {address}",
        "confirm_landmark": "लैंडमार्क: {landmark}",
        "confirm_prepaid": "भुगतान: प्रीपेड में बदलें (पेमेंट लिंक अलग से मिलेगा)",
        "confirm_tail": "पुष्टि के लिए YES, बदलने के लिए NO लिखें।",
        "done": "हो गया, धन्यवाद! {lines}हम योजना के अनुसार डिलीवर करेंगे। बंद करने के लिए कभी भी STOP लिखें।",
        "done_lines_slot": "दोबारा डिलीवरी {date}, {slot} के लिए शेड्यूल हो गई। ",
        "done_lines_addr": "पता अपडेट हो गया। ",
        "done_lines_prepaid": "प्रीपेड में बदल दिया गया। ",
        "rto_closed": "समझ गए। हमने नोट कर लिया है कि यह ऑर्डर डिलीवर नहीं होगा और विक्रेता को वापस भेजा जाएगा। बताने के लिए धन्यवाद।",
        "rto_confirm_q": "समझ गए। क्या हम डिलीवरी रद्द करके ऑर्डर विक्रेता को वापस भेज दें? पुष्टि के लिए YES लिखें, या बताएँ कि डिलीवरी चाहिए।",
        "closed_abuse": "हमें खेद है कि आपको परेशानी हुई। हम यह चैट यहीं बंद कर रहे हैं; ज़रूरत पड़ी तो हमारी सपोर्ट टीम संपर्क करेगी। अपना ध्यान रखें।",
        "optout": "आपको ऑप्ट-आउट कर दिया गया है। अब आपको हमारी ओर से कोई संदेश नहीं आएगा।",
        "reminder": "आपकी डिलीवरी (AWB {awb}) के बारे में एक छोटा रिमाइंडर। {ask}",
        "already_done": "आपका अनुरोध पहले ही दर्ज हो चुका है। बदलाव के लिए हमारी सपोर्ट टीम मदद करेगी। बंद करने के लिए STOP लिखें।",
        "human": "धन्यवाद। हमारी टीम का कोई सदस्य जल्द ही यहीं आपसे बात करेगा।",
        "refund_q": "मैं यहाँ कीमत या भुगतान से जुड़े वादे नहीं कर सकता; वह विक्रेता की सपोर्ट टीम देखती है। तब तक, {ask}",
        "off_topic": "मैं केवल आपके ऑर्डर की डिलीवरी में मदद कर सकता हूँ। {ask}",
        "write_failed": "धन्यवाद, हमने आपका अनुरोध नोट कर लिया है। हमारी टीम जल्द अंतिम विवरण की पुष्टि करेगी।",
        "slot_taken_prepaid": "ठीक है, हम इस ऑर्डर को प्रीपेड में बदल देंगे। ",
    },
    "ta": {
        "open_unreachable": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். உங்கள் ஆர்டரை (AWB {awb}) டெலிவரி செய்ய முயன்றோம், ஆனால் உங்களை தொடர்பு கொள்ள முடியவில்லை. மீண்டும் எப்போது வரலாம்? தயவுசெய்து நாள் மற்றும் நேரத்தை (காலை / மதியம் / மாலை) சொல்லுங்கள். நிறுத்த STOP என்று அனுப்புங்கள்.",
        "open_wrong_address": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். முகவரி தவறாக அல்லது முழுமையற்றதாக இருப்பதால் உங்கள் ஆர்டரை (AWB {awb}) டெலிவரி செய்ய முடியவில்லை. சரியான முழு முகவரி, 6 இலக்க பின்கோடு மற்றும் அருகிலுள்ள அடையாளத்தை அனுப்புங்கள். நிறுத்த STOP என்று அனுப்புங்கள்.",
        "open_not_ordered": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். AWB {awb} ஆர்டரை நீங்கள் செய்யவில்லை என்று கூரியரிடம் கூறப்பட்டது. நீங்கள் ஆர்டர் செய்தீர்களா? டெலிவரி வேண்டுமெனில் YES, ஆர்டர் செய்யவில்லை எனில் NO என்று அனுப்புங்கள். நிறுத்த STOP என்று அனுப்புங்கள்.",
        "open_refused": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். உங்கள் ஆர்டர் (AWB {awb}) டெலிவரி மறுக்கப்பட்டது. தவறுதலாக நடந்திருந்தால் மீண்டும் முயல்வோம். டெலிவரி வேண்டுமா? YES என்று அனுப்புங்கள் அல்லது பிரச்சனையை சொல்லுங்கள். நிறுத்த STOP என்று அனுப்புங்கள்.",
        "ask_slot": "எந்த நாள் மற்றும் நேரம் உங்களுக்கு ஏற்றது? {window} இடையே தேர்ந்தெடுங்கள். நேரம்: காலை, மதியம், மாலை.",
        "ask_date": "நன்றி. எந்த நாள் டெலிவரி செய்யலாம்? {window} இடையே தேர்ந்தெடுங்கள்.",
        "ask_time": "சரி. எந்த நேரம் வேண்டும்: காலை, மதியம் அல்லது மாலை?",
        "bad_date": "மன்னிக்கவும், {window} இடையே மட்டுமே திட்டமிட முடியும், ஞாயிற்றுக்கிழமை அல்ல. எந்த நாள் ஏற்றது?",
        "ask_address": "சரியான முழு முகவரியை (வீடு/பிளாட், தெரு, பகுதி, நகரம்) 6 இலக்க பின்கோடுடன் அனுப்புங்கள்.",
        "ask_pincode": "நன்றி. இந்த முகவரியின் 6 இலக்க பின்கோடையும் அனுப்புங்கள்.",
        "bad_pincode": "இந்த பின்கோடு சரியாக இல்லை. சரியான 6 இலக்க பின்கோடை அனுப்புங்கள்.",
        "unserviceable": "மன்னிக்கவும், பின்கோடு {pincode} க்கு இப்போது டெலிவரி செய்ய முடியாது. வேறு முகவரி அல்லது பின்கோடு உள்ளதா?",
        "ask_landmark": "முகவரிக்கு அருகில் ஏதேனும் அடையாளம் உள்ளதா (கடை, கோயில், பள்ளி...)? சொல்லுங்கள், அல்லது SKIP என்று அனுப்புங்கள்.",
        "confirm_head": "இந்த விவரங்களை உறுதிப்படுத்துங்கள்:",
        "confirm_slot": "டெலிவரி: {date}, {slot}",
        "confirm_addr": "முகவரி: {address}",
        "confirm_landmark": "அடையாளம்: {landmark}",
        "confirm_prepaid": "கட்டணம்: ப்ரீபெய்டுக்கு மாற்றவும் (கட்டண இணைப்பு தனியாக வரும்)",
        "confirm_tail": "உறுதிப்படுத்த YES, மாற்ற NO என்று அனுப்புங்கள்.",
        "done": "முடிந்தது, நன்றி! {lines}திட்டமிட்டபடி டெலிவரி செய்வோம். எப்போது வேண்டுமானாலும் நிறுத்த STOP என்று அனுப்புங்கள்.",
        "done_lines_slot": "மறு டெலிவரி {date}, {slot} க்கு திட்டமிடப்பட்டது. ",
        "done_lines_addr": "முகவரி புதுப்பிக்கப்பட்டது. ",
        "done_lines_prepaid": "ப்ரீபெய்டுக்கு மாற்றப்பட்டது. ",
        "rto_closed": "புரிந்தது. இந்த ஆர்டர் டெலிவரி செய்யப்படாது, விற்பனையாளருக்கு திருப்பி அனுப்பப்படும் என்று பதிவு செய்துள்ளோம். தெரிவித்ததற்கு நன்றி.",
        "rto_confirm_q": "புரிந்தது. டெலிவரியை ரத்து செய்து ஆர்டரை விற்பனையாளருக்கு திருப்பி அனுப்பலாமா? உறுதிப்படுத்த YES என்று அனுப்புங்கள், அல்லது டெலிவரி வேண்டுமெனில் சொல்லுங்கள்.",
        "closed_abuse": "உங்களுக்கு சிரமம் ஏற்பட்டதற்கு வருந்துகிறோம். இந்த உரையாடலை இங்கே முடிக்கிறோம்; தேவைப்பட்டால் எங்கள் ஆதரவுக் குழு தொடர்பு கொள்ளும். கவனமாக இருங்கள்.",
        "optout": "நீங்கள் விலக்கப்பட்டுள்ளீர்கள். இனி எங்களிடமிருந்து செய்திகள் வராது.",
        "reminder": "உங்கள் டெலிவரி (AWB {awb}) பற்றிய சிறு நினைவூட்டல். {ask}",
        "already_done": "உங்கள் கோரிக்கை ஏற்கனவே பதிவாகிவிட்டது. மாற்றத்திற்கு எங்கள் ஆதரவுக் குழு உதவும். நிறுத்த STOP என்று அனுப்புங்கள்.",
        "human": "நன்றி. எங்கள் குழு உறுப்பினர் விரைவில் இங்கேயே உங்களிடம் பேசுவார்.",
        "refund_q": "விலை அல்லது பணம் தொடர்பான வாக்குறுதிகளை என்னால் இங்கே தர முடியாது; அதை விற்பனையாளரின் ஆதரவுக் குழு பார்க்கும். அதுவரை, {ask}",
        "off_topic": "உங்கள் ஆர்டரின் டெலிவரி தொடர்பாக மட்டுமே என்னால் உதவ முடியும். {ask}",
        "write_failed": "நன்றி, உங்கள் கோரிக்கையை பதிவு செய்துள்ளோம். எங்கள் குழு விரைவில் இறுதி விவரங்களை உறுதிப்படுத்தும்.",
        "slot_taken_prepaid": "சரி, இந்த ஆர்டரை ப்ரீபெய்டுக்கு மாற்றுவோம். ",
    },
}

_MONTHS = {
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}


def norm_lang(lang: str | None) -> str:
    l = (lang or "en").lower()
    if l.startswith("hinglish") or l in ("hin-latn", "hi-latn", "hi_en", "hi-en"):
        return "hinglish"
    if l.startswith("hi"):
        return "hi"
    if l.startswith("ta"):
        return "ta"
    return "en"


def t(lang: str, key: str, **kw) -> str:
    lang = norm_lang(lang)
    tpl = T[lang].get(key) or T["en"][key]
    return tpl.format(**kw)


def fmt_date(d: date) -> str:
    return f"{d.day} {_MONTHS['en'][d.month - 1]} ({d.strftime('%a')})"


def slot_label(lang: str, slot: str) -> str:
    return SLOT_LABEL[norm_lang(lang)][slot]


def window(today: date, last: date) -> str:
    return f"{fmt_date(today)} to {fmt_date(last)}"


# ---- openers for the two reasons without one, plus "one thing at a time" lines. Hindi/Tamil wording should be read by a native speaker.
T["en"].update({
    "open_cod_not_ready": "Hi {name}, this is {brand}'s delivery team. We tried to deliver your order (AWB {awb}) but the cash for delivery was not ready. You can pay online instead, or pick a new delivery day. Reply ONLINE to switch to online payment, or send a day and time slot (morning / afternoon / evening). Reply STOP to opt out.",
    "open_future": "Hi {name}, this is {brand}'s delivery team. We understand you want your order (AWB {awb}) delivered on a later day. Which day and time slot (morning / afternoon / evening) should we deliver? Reply STOP to opt out.",
    "ask_refused": "I understand. Send a day and time slot if you would like us to try delivering again, or say \"return it\" and we will send it back to the seller.",
    "clarify": "I saw more than one request in your message. Let us take them one at a time. {ask}",
    "unclear": "Sorry, I did not quite get that. {ask}",
})
T["hinglish"].update({
    "open_cod_not_ready": "Namaste {name}, main {brand} ki delivery team se hoon. Aapke order (AWB {awb}) ki delivery par cash ready nahi tha. Aap online pay kar sakte hain ya nayi delivery date chun sakte hain. Online payment ke liye ONLINE likhein, ya din aur slot (subah / dopahar / shaam) bhejein. Band karne ke liye STOP likhein.",
    "open_future": "Namaste {name}, main {brand} ki delivery team se hoon. Aap apna order (AWB {awb}) kisi aur din chahte hain. Kaun sa din aur slot (subah / dopahar / shaam) theek rahega? Band karne ke liye STOP likhein.",
    "ask_refused": "Samajh gaya. Dobara delivery chahiye to din aur slot bhejein, ya \"return it\" likhein, hum order seller ko wapas bhej denge.",
    "clarify": "Aapke message mein ek se zyada baatein hain. Hum ek-ek karke karte hain. {ask}",
    "unclear": "Maaf kijiye, main samajh nahi paaya. {ask}",
})
T["hi"].update({
    "open_cod_not_ready": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। आपके ऑर्डर (AWB {awb}) की डिलीवरी पर कैश तैयार नहीं था। आप ऑनलाइन भुगतान कर सकते हैं या नया दिन चुन सकते हैं। ऑनलाइन भुगतान के लिए ONLINE लिखें, या दिन और स्लॉट (सुबह / दोपहर / शाम) भेजें। बंद करने के लिए STOP लिखें।",
    "open_future": "नमस्ते {name}, मैं {brand} की डिलीवरी टीम से हूँ। आप अपना ऑर्डर (AWB {awb}) किसी और दिन चाहते हैं। कौन सा दिन और स्लॉट (सुबह / दोपहर / शाम) ठीक रहेगा? बंद करने के लिए STOP लिखें।",
    "ask_refused": "समझ गया। दोबारा डिलीवरी चाहिए तो दिन और स्लॉट भेजें, या \"return it\" लिखें, हम ऑर्डर विक्रेता को वापस भेज देंगे।",
    "clarify": "आपके संदेश में एक से ज़्यादा बातें हैं। हम एक-एक करके करते हैं। {ask}",
    "unclear": "माफ़ कीजिए, मैं समझ नहीं पाया। {ask}",
})
T["ta"].update({
    "open_cod_not_ready": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். உங்கள் ஆர்டர் (AWB {awb}) டெலிவரியின் போது பணம் தயாராக இல்லை. ஆன்லைனில் பணம் செலுத்தலாம் அல்லது புதிய நாளைத் தேர்ந்தெடுக்கலாம். ஆன்லைன் கட்டணத்திற்கு ONLINE என்று எழுதுங்கள், அல்லது நாள் மற்றும் நேரம் (காலை / மதியம் / மாலை) அனுப்புங்கள். நிறுத்த STOP என்று எழுதுங்கள்.",
    "open_future": "வணக்கம் {name}, நான் {brand} டெலிவரி குழுவிலிருந்து பேசுகிறேன். உங்கள் ஆர்டர் (AWB {awb}) வேறொரு நாளில் வேண்டும் என்று அறிந்தோம். எந்த நாள் மற்றும் நேரம் (காலை / மதியம் / மாலை) வசதியாக இருக்கும்? நிறுத்த STOP என்று எழுதுங்கள்.",
    "ask_refused": "புரிகிறது. மீண்டும் டெலிவரி வேண்டுமென்றால் நாள் மற்றும் நேரத்தை அனுப்புங்கள், அல்லது \"return it\" என்று எழுதுங்கள், ஆர்டரை விற்பனையாளரிடம் திருப்பி அனுப்புவோம்.",
    "clarify": "உங்கள் செய்தியில் ஒன்றுக்கு மேற்பட்ட கோரிக்கைகள் உள்ளன. ஒவ்வொன்றாகப் பார்ப்போம். {ask}",
    "unclear": "மன்னிக்கவும், எனக்குப் புரியவில்லை. {ask}",
})


# ---- per-brand slot limits (G2). Hindi/Tamil wording should be read by a native speaker.
T["en"]["slot_not_offered"] = "Sorry, {brand} can only deliver in these slots: {slots}. Which of these suits you?"
T["hinglish"]["slot_not_offered"] = "Maaf kijiye, {brand} sirf in slots mein delivery karta hai: {slots}. Inmein se kaun sa theek rahega?"
T["hi"]["slot_not_offered"] = "माफ़ कीजिए, {brand} केवल इन स्लॉट में डिलीवरी करता है: {slots}। इनमें से कौन सा ठीक रहेगा?"
T["ta"]["slot_not_offered"] = "மன்னிக்கவும், {brand} இந்த நேரங்களில் மட்டுமே டெலிவரி செய்கிறது: {slots}. இவற்றில் எது வசதி?"
