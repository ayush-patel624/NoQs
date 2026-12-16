const API_KEY = "YOUR_GOOGLE_API_KEY"; // Replace with your Google AI Studio API key

/**
 * Classifies customer feedback into Positive, Negative, or Neutral.
 *
 * @param {string} text The customer feedback text to classify.
 * @return {string} The sentiment category (Positive, Negative, or Neutral).
 * @customfunction
 */
function AI_CLASSIFY(text) {
  // Return "Pending" if the cell is empty
  if (!text || text.toString().trim() === "") {
    return "Pending";
  }

  const url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions";

  const payload = {
    model: "gemini-3.5-flash-lite",
    temperature: 0,
    max_tokens: 20, // Low output token limit to keep API costs minimal
    messages: [
      {
        role: "system",
        content: "Classify the following customer feedback into exactly one category: Positive, Negative, or Neutral. Return only the category name with no extra text or punctuation."
      },
      {
        role: "user",
        content: "Feedback: " + text.toString()
      }
    ]
  };

  const options = {
    method: "post",
    contentType: "application/json",
    headers: {
      "Authorization": "Bearer " + API_KEY
    },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true
  };

  try {
    const response = UrlFetchApp.fetch(url, options);
    const statusCode = response.getResponseCode();

    if (statusCode !== 200) {
      return "Error";
    }

    const json = JSON.parse(response.getContentText());
    return json.choices[0].message.content.trim();
  } catch (e) {
    return "Error";
  }
}

/**
 * Run this function ONCE from the editor to authorize external API access.
 */
function testAuth() {
  const result = AI_CLASSIFY("The shipping took forever and the box was damaged.");
  Logger.log("Test Result: " + result);
}
