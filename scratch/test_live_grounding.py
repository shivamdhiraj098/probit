import os
from dotenv import load_dotenv
load_dotenv('tools/research_ingestion/.env')

from tools.research_ingestion.verification.grounding import verify_draft_grounding
from tools.research_ingestion.editorial.correction_pass import rewrite_causal_statement

source_record = {
    'title': 'Machine Talk: How Verbal Embodiment in Conversational AI Shapes Consumer–Brand Relationships',
    'authors': ['Kim', 'Author'],
    'publicationYear': 2023,
    'journal': 'Journal of Consumer Research',
    'studyType': 'observational',
    'abstract': '''Abstract This research shows that AI-based conversational interfaces can have a profound impact on consumer–brand relationships. We develop a conceptual model of verbal embodiment in technology-mediated communication that integrates three key properties of human-to-human dialogue—(1) turn-taking (i.e., alternating contributions by the two parties), (2) turn initiation (i.e., the act of initiating the next turn in a sequence), and (3) grounding between turns (i.e., acknowledging the other party’s contribution by restating or rephrasing it). These fundamental conversational properties systematically shape consumers’ perception of an AI-based conversational interface, their perception of the brand that the interface represents, and their behavior in connection with that brand. Converging evidence from four studies shows that these dialogue properties enhance the perceived humanness of the interface, which in turn promotes more intimate consumer–brand relationships and more favorable behavioral brand outcomes (greater recommendation acceptance, willingness to pay a price premium, brand advocacy, and brand loyalty). Moreover, we show that these effects are reduced in contexts requiring less mutual understanding between the consumer and the brand. This research highlights how fundamental principles of human-to-human communication can be harnessed to design more intimate consumer–brand interactions in an increasingly AI-driven marketplace.'''
}

# The revised statement
finding = (
    "Converging evidence from four studies demonstrates that three core dialogue properties "
    "(turn-taking, turn initiation, and conversational grounding) enhance an interface's perceived humanness, "
    "which in turn is linked to more intimate consumer–brand relationships and more favorable brand behaviors "
    "(including recommendation acceptance, willingness to pay a price premium, brand advocacy, and brand loyalty), "
    "with these effects being reduced in contexts requiring less mutual understanding."
)

draft = {
    'title': 'How Human-Like AI Dialogue Builds Stronger Brand Relationships',
    'summary': 'This research examines how conversational AI interfaces impact consumer-brand relationships through verbal embodiment (conversational design modeled after human-to-human dialogue). The authors study three key conversational properties: turn-taking (alternating exchanges between customer and AI), turn initiation (the system proactively starting a dialogue turn), and conversational grounding (acknowledging and restating customer statements). Across four studies, the authors find that integrating these dialogue behaviors enhances the perceived humanness of the AI interface, promoting more intimate brand relationships, higher recommendation acceptance, greater brand advocacy, and increased willingness to pay a price premium. However, the positive effects diminish in transactional contexts requiring little mutual understanding between the consumer and brand. Rather than adopting superficial conversational gimmicks, brand managers and conversational product designers should carefully calibrate AI dialogue properties to match task intimacy requirements and customer expectations.',
    'whatResearchFound': [
        finding,
        "The three core dialogue properties examined are turn-taking (alternating contributions), turn initiation (initiating the next sequence), and conversational grounding (acknowledging contributions by restating or rephrasing).",
        "The positive relational and behavioral effects of verbal embodiment are reduced in contexts requiring less mutual understanding between the consumer and the brand."
    ],
    'limitations': [
        'The positive effects of verbal embodiment are reduced in commercial contexts requiring less mutual understanding between consumer and brand.'
    ],
    'howYouMightApplyIt': [
        'Design conversational AI and chatbot dialogue flows with turn-taking and conversational grounding to enhance brand intimacy in consultative customer journeys.'
    ],
    'professionalApplications': {
        'marketing': 'Incorporate turn-taking and conversational grounding in brand chatbots to drive higher brand advocacy and willingness to pay a price premium.',
        'product_design': 'Structure conversational UI/UX to allow the AI to initiate turns and explicitly acknowledge user inputs through rephrasing, enhancing the perceived humanness of the interface.'
    }
}

words = draft['summary'].split()
print(f'Summary word count: {len(words)} (Must be 150-220)')

res = verify_draft_grounding(draft, source_record, force_deterministic=False)
print('isFullySupported:', res.isFullySupported)
print('hallucinationDetected:', res.hallucinationDetected)
print('groundingScore:', res.groundingScore)
print('unsupportedClaims:', res.unsupportedClaims)
print('verifiedProfessionalApplications:', res.verifiedProfessionalApplications)
print('critique:', res.critique)
