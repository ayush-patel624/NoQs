# Case Study: Choosing Document Storage Instead of Vector or Tabular Storage

For this project, I chose Google Docs as the primary knowledge store because the main output is a human-readable learning resource: a video summary followed by five multiple-choice questions, their answer options, correct answers, and rationales. This information is naturally consumed as a document. Headings, paragraphs, and bullet lists preserve the order and context of the material, making it easy for a learner to review, share, print, or revisit later.

A tabular store such as Google Sheets would be a better fit if the primary requirement were structured analysis across many videos. For example, each quiz question could be a row with separate columns for the video ID, question, four options, answer, and rationale. That layout supports filtering, sorting, counting topics, and exporting records. However, it is less convenient for reading a coherent set of notes as a single learning artifact.

A vector database is useful when users need semantic retrieval, such as asking questions across hundreds of stored transcripts and retrieving conceptually similar passages. This version does not implement retrieval-augmented generation or cross-video semantic search, so creating embeddings and maintaining a vector index would add complexity without solving a current requirement.

Google Docs is therefore the simplest appropriate persistence layer for this deliverable. The pipeline can later add Sheets for analytics or vector storage for semantic search without changing the transcript extraction and Gemini synthesis stages.
