/**
 * Lightweight multi-language i18n dictionary (EN / HI / MR / TA)
 * Usage: add data-i18n="key" on DOM elements and call i18n.translatePage(lang)
 */
(function (global) {
  const DICT = {
    en: {
      nav_dashboard: "Dashboard",
      nav_crop_health: "Crop Health",
      nav_compare: "Compare Fields",
      nav_tasks: "Task Calendar",
      nav_watering: "Smart Watering",
      nav_fertilizer: "Smart Fertilizer",
      nav_yield: "AI Yield",
      nav_esp32: "ESP32 Monitor",
      hero_title: "Smart Precision Farming",
      hero_sub: "Real-time IoT telemetry, Sentinel-2 satellite intelligence & AI advisory",
      stat_moisture: "Soil Moisture",
      stat_temp: "Temperature",
      stat_humidity: "Humidity",
      stat_pump: "Pump Status",
      weather_title: "7-Day Weather Forecast",
      install_app: "Install App"
    },
    hi: {
      nav_dashboard: "डैशबोर्ड",
      nav_crop_health: "फसल स्वास्थ्य",
      nav_compare: "खेत तुलना",
      nav_tasks: "कार्य कैलेंडर",
      nav_watering: "स्मार्ट सिंचाई",
      nav_fertilizer: "स्मार्ट उर्वरक",
      nav_yield: "एआई उपज",
      nav_esp32: "ईएसपी32 मॉनिटर",
      hero_title: "स्मार्ट सटीक खेती",
      hero_sub: "रीयल-टाइम IoT सेंसर, सैटेलाइट और एआई कृषि सलाह",
      stat_moisture: "मिट्टी की नमी",
      stat_temp: "तापमान",
      stat_humidity: "आर्द्रता",
      stat_pump: "पंप स्थिति",
      weather_title: "7-दिन का मौसम पूर्वानुमान",
      install_app: "ऐप इंस्टॉल करें"
    },
    mr: {
      nav_dashboard: "डॅशबोर्ड",
      nav_crop_health: "पीक आरोग्य",
      nav_compare: "शेत तुलना",
      nav_tasks: "काम कॅलेंडर",
      nav_watering: "स्मार्ट सिंचन",
      nav_fertilizer: "स्मार्ट खते",
      nav_yield: "AI उत्पन्न",
      nav_esp32: "ESP32 मॉनिटर",
      hero_title: "स्मार्ट अचूक शेती",
      hero_sub: "रिअल-टाइम IoT सेन्सर, उपग्रह माहिती आणि AI सल्ला",
      stat_moisture: "मातीतील ओलावा",
      stat_temp: "तापमान",
      stat_humidity: "आर्द्रता",
      stat_pump: "पंप स्थिती",
      weather_title: "7-दिवसांचा हवामान अंदाज",
      install_app: "अ‍ॅप इन्स्टॉल करा"
    },
    ta: {
      nav_dashboard: "டாஷ்போர்டு",
      nav_crop_health: "பயிர் ஆரோக்கியம்",
      nav_compare: "வயல் ஒப்பீடு",
      nav_tasks: "பணி நாட்காட்டி",
      nav_watering: "ஸ்மார்ட் நீர்ப்பாசனம்",
      nav_fertilizer: "ஸ்மார்ட் உரம்",
      nav_yield: "AI மகசூல்",
      nav_esp32: "ESP32 மானிட்டர்",
      hero_title: "ஸ்மார்ட் துல்லிய விவசாயம்",
      hero_sub: "நேரலை IoT சென்சார்கள், செயற்கைக்கோள் மற்றும் AI ஆலோசனை",
      stat_moisture: "மண் ஈரப்பதம்",
      stat_temp: "வெப்பநிலை",
      stat_humidity: "ஈரப்பதம்",
      stat_pump: "பம்ப் நிலை",
      weather_title: "7-நாள் வானிலை முன்னறிவிப்பு",
      install_app: "செயலியை நிறுவு"
    }
  };

  function translatePage(lang) {
    const chosen = DICT[lang] ? lang : "en";
    try { localStorage.setItem("krishi_lang", chosen); } catch (e) {}
    const table = DICT[chosen];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      if (table[key]) {
        el.textContent = table[key];
      }
    });
    const sel = document.getElementById("languageSelect");
    if (sel && sel.value !== chosen) sel.value = chosen;
  }

  function init() {
    let saved = "en";
    try { saved = localStorage.getItem("krishi_lang") || "en"; } catch (e) {}
    translatePage(saved);
  }

  global.i18n = { DICT, translatePage, init };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})(window);
