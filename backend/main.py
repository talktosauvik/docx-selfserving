import functions_framework
import os
import json
import base64
import urllib.request
import urllib.error
from datetime import datetime, timezone
from google.cloud import documentai_v1 as documentai
from google.cloud import documentai_v1beta3 as documentai_v1beta3
from google.cloud import storage
from google.cloud import bigquery
import google.auth
import google.auth.transport.requests
from typing import Optional, List
from pydantic import BaseModel, Field

# ======================================================================================
# Pydantic Schemas for Controlled Generation (Gemini Track)
# ======================================================================================

# Nested list-item / table schemas
class DisputedItem(BaseModel):
    item_type: Optional[str] = Field(None, description="Type of item, e.g. Primary Consumer PII, Former Name, Trade Account, Bankruptcy")
    account_number: Optional[str] = Field(None, description="The account/file number, e.g. FEF3, DE323, or 1632037979569")
    information_reported: Optional[str] = None
    dispute_reason: Optional[str] = None

class TransactionItem(BaseModel):
    date: Optional[str] = None
    description: Optional[str] = None
    reference_number: Optional[str] = None
    amount: Optional[str] = None

class AccountActivityItem(BaseModel):
    date: Optional[str] = None
    description: Optional[str] = None
    reference_number: Optional[str] = None
    amount: Optional[str] = None

class InvestigationLogItem(BaseModel):
    date: Optional[str] = None
    description: Optional[str] = None
    investigator_id: Optional[str] = None
    balance_impact: Optional[str] = None

# Main Class models
class DisputeLetterModel(BaseModel):
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    sender_dob: Optional[str] = None
    sender_ssn: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    letter_date: Optional[str] = None
    subject: Optional[str] = None
    letter_body: Optional[str] = None
    disputed_items: Optional[List[DisputedItem]] = None

class DriversLicenseModel(BaseModel):
    license_number: Optional[str] = None
    full_name: Optional[str] = None
    address: Optional[str] = None
    date_of_birth: Optional[str] = None
    sex: Optional[str] = None
    height: Optional[str] = None
    eye_color: Optional[str] = None
    issue_date: Optional[str] = None
    expiration_date: Optional[str] = None
    restrictions: Optional[str] = None
    endorsements: Optional[str] = None
    class_name: Optional[str] = Field(None, alias="class")
    issuing_state: Optional[str] = None

class UtilityBillModel(BaseModel):
    provider_name: Optional[str] = None
    provider_address: Optional[str] = None
    billing_date: Optional[str] = None
    statement_date: Optional[str] = None
    account_number: Optional[str] = None
    customer_name: Optional[str] = None
    service_address: Optional[str] = None
    billing_address: Optional[str] = None
    total_amount_due: Optional[str] = None
    payment_due_date: Optional[str] = None
    previous_balance: Optional[str] = None
    payments_received: Optional[str] = None
    new_charges: Optional[str] = None
    service_period: Optional[str] = None

class W2FormModel(BaseModel):
    employee_name: Optional[str] = None
    employee_ssn: Optional[str] = None
    employee_address: Optional[str] = None
    employer_name: Optional[str] = None
    employer_address: Optional[str] = None
    employer_ein: Optional[str] = None
    tax_year: Optional[str] = None
    wages_tips_compensation: Optional[str] = None
    federal_income_tax_withheld: Optional[str] = None
    social_security_wages: Optional[str] = None
    social_security_tax_withheld: Optional[str] = None
    medicare_wages_tips: Optional[str] = None
    medicare_tax_withheld: Optional[str] = None
    employer_state_id: Optional[str] = None
    state_wages: Optional[str] = None
    state_income_tax_withheld: Optional[str] = None

class BirthCertificateModel(BaseModel):
    person_full_name: Optional[str] = None
    date_of_birth: Optional[str] = None
    place_of_birth: Optional[str] = None
    gender: Optional[str] = None
    father_full_name: Optional[str] = None
    father_place_of_birth: Optional[str] = None
    mother_full_name: Optional[str] = None
    mother_place_of_birth: Optional[str] = None
    certificate_number: Optional[str] = None
    registration_date: Optional[str] = None
    registrar_name: Optional[str] = None
    current_residential_address: Optional[str] = None

class Form1099Model(BaseModel):
    payer_name: Optional[str] = None
    payer_address: Optional[str] = None
    payer_tin: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_tin: Optional[str] = None
    tax_year: Optional[str] = None
    nonemployee_compensation: Optional[str] = None
    federal_tax_withheld: Optional[str] = None
    state_wages: Optional[str] = None
    state_tax_withheld: Optional[str] = None

class CcStatementModel(BaseModel):
    issuer_name: Optional[str] = None
    issuer_address: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    card_number: Optional[str] = None
    card_type: Optional[str] = None
    billing_address: Optional[str] = None
    statement_date: Optional[str] = None
    payment_due_date: Optional[str] = None
    credit_limit: Optional[str] = None
    available_credit: Optional[str] = None
    previous_balance: Optional[str] = None
    payments_and_credits: Optional[str] = None
    purchases_and_other_charges: Optional[str] = None
    cash_advances: Optional[str] = None
    fees: Optional[str] = None
    interest_charges: Optional[str] = None
    new_balance: Optional[str] = None
    minimum_payment_due: Optional[str] = None
    transaction_history: Optional[List[TransactionItem]] = None

class BankStatementModel(BaseModel):
    bank_name: Optional[str] = None
    bank_address: Optional[str] = None
    account_number: Optional[str] = None
    account_type: Optional[str] = None
    customer_name: Optional[str] = None
    statement_period_start: Optional[str] = None
    statement_period_end: Optional[str] = None
    starting_balance: Optional[str] = None
    deposits: Optional[str] = None
    withdrawals: Optional[str] = None
    ending_balance: Optional[str] = None
    interest_earned: Optional[str] = None
    fees_charged: Optional[str] = None

class EarningStatementModel(BaseModel):
    employer_name: Optional[str] = None
    employer_address: Optional[str] = None
    employee_name: Optional[str] = None
    employee_address: Optional[str] = None
    employee_ssn: Optional[str] = None
    pay_period_start: Optional[str] = None
    pay_period_end: Optional[str] = None
    pay_date: Optional[str] = None
    gross_wages_current: Optional[str] = None
    gross_wages_ytd: Optional[str] = None
    net_pay_current: Optional[str] = None
    net_pay_ytd: Optional[str] = None
    federal_tax_withheld: Optional[str] = None
    social_security_tax_withheld: Optional[str] = None
    medicare_tax_withheld: Optional[str] = None
    state_tax_withheld: Optional[str] = None
    deduction_details: Optional[str] = None

class BankruptcyFilingModel(BaseModel):
    court_name: Optional[str] = None
    case_number: Optional[str] = None
    debtor_name: Optional[str] = None
    debtor_address: Optional[str] = None
    joint_debtor_name: Optional[str] = None
    filing_date: Optional[str] = None
    chapter_number: Optional[str] = None
    trustee_name: Optional[str] = None
    trustee_address: Optional[str] = None
    attorney_name: Optional[str] = Field(None, description="Look for Arthur T. Testman or similar listed under debtor's attorney")
    attorney_address: Optional[str] = None
    attorney_phone: Optional[str] = None
    total_assets: Optional[str] = None
    total_liabilities: Optional[str] = None
    status_of_meeting_of_creditors: Optional[str] = None
    full_document_text: Optional[str] = None

class SettlementStatementModel(BaseModel):
    borrower_name: Optional[str] = None
    seller_name: Optional[str] = None
    lender_name: Optional[str] = None
    property_address: Optional[str] = None
    settlement_agent: Optional[str] = None
    settlement_date: Optional[str] = None
    purchase_price: Optional[str] = None
    loan_amount: Optional[str] = None
    earnest_money_deposit: Optional[str] = None
    closing_costs: Optional[str] = None
    due_to_close: Optional[str] = None
    seller_proceeds: Optional[str] = None
    account_number: Optional[str] = None
    original_debt_balance: Optional[str] = None
    settlement_payment_received: Optional[str] = None
    forgiven_balance: Optional[str] = None
    current_balance: Optional[str] = None
    account_activity: Optional[List[AccountActivityItem]] = None

class AccountInquiryStatementModel(BaseModel):
    creditor_name: Optional[str] = None
    account_number: Optional[str] = None
    account_holder_name: Optional[str] = None
    status: Optional[str] = None
    balance: Optional[str] = None
    credit_limit: Optional[str] = None
    high_balance: Optional[str] = None
    opening_date: Optional[str] = None
    past_due_amount: Optional[str] = None
    payment_history: Optional[str] = None
    inquiry_type: Optional[str] = None
    reported_balance: Optional[str] = None
    valid_debt_found: Optional[str] = None
    system_investigation_log: Optional[List[InvestigationLogItem]] = None


class DocumentValidationItem(BaseModel):
    document_title: Optional[str] = Field(None, description="The title of the document (e.g. US Passport). Extract only typed/written text; do not include blank filler lines or underscores.")
    issuing_authority: Optional[str] = Field(None, description="The issuing authority (e.g. USA, State of TX). Extract only actual typed or handwritten text. Do NOT include form blank spaces, repeating underscores, or trailing lines.")
    document_number: Optional[str] = Field(None, description="The document number. Do NOT include empty printed underlines or trailing underscores.")
    expiration_date: Optional[str] = Field(None, description="The expiration date of the document.")

class I9FormModel(BaseModel):
    # Section 1: Employee Information
    employee_last_name: Optional[str] = Field(None, description="Last Name (Family Name) from Section 1")
    employee_first_name: Optional[str] = Field(None, description="First Name (Given Name) from Section 1")
    employee_middle_initial: Optional[str] = Field(None, description="Middle Initial from Section 1")
    employee_other_names_used: Optional[str] = Field(None, description="Other Names Used (if any) from Section 1")
    employee_address: Optional[str] = Field(None, description="Full address of employee (Street Name, Number, Apt, City, State, Zip)")
    employee_dob: Optional[str] = Field(None, description="Date of Birth (mm/dd/yyyy)")
    employee_ssn: Optional[str] = Field(None, description="Social Security Number")
    employee_email: Optional[str] = Field(None, description="Email Address")
    employee_telephone: Optional[str] = Field(None, description="Telephone Number")

    # Attestation checkboxes
    attestation_citizen_of_us: Optional[bool] = Field(None, description="True if the checkbox 'A citizen of the United States' is checked, else False")
    attestation_noncitizen_national: Optional[bool] = Field(None, description="True if the checkbox 'A noncitizen national of the United States' is checked, else False")
    attestation_lawful_permanent_resident: Optional[bool] = Field(None, description="True if the checkbox 'A lawful permanent resident' is checked, else False")
    attestation_alien_authorized: Optional[bool] = Field(None, description="True if the checkbox 'An alien authorized to work' is checked, else False")
    
    alien_registration_number: Optional[str] = Field(None, description="Alien Registration Number/USCIS Number, if provided")
    i94_admission_number: Optional[str] = Field(None, description="Form I-94 Admission Number, if provided")
    foreign_passport_number: Optional[str] = Field(None, description="Foreign Passport Number, if provided")
    foreign_passport_country: Optional[str] = Field(None, description="Country of Issuance for Foreign Passport, if provided")
    
    employee_signature: Optional[str] = Field(None, description="Text representing signature or handwriting in signature box")
    employee_signature_date: Optional[str] = Field(None, description="Date of signature (mm/dd/yyyy)")

    # Section 2: Employer Review and Verification
    list_a_documents: Optional[List[DocumentValidationItem]] = Field(None, description="Documents listed under List A (up to 3)")
    list_b_documents: Optional[List[DocumentValidationItem]] = Field(None, description="Documents listed under List B")
    list_c_documents: Optional[List[DocumentValidationItem]] = Field(None, description="Documents listed under List C")

    employment_first_day: Optional[str] = Field(None, description="Employee's first day of employment (mm/dd/yyyy)")
    employer_signature: Optional[str] = Field(None, description="Text/name in employer signature box")
    employer_signature_date: Optional[str] = Field(None, description="Date of employer signature")
    employer_title: Optional[str] = Field(None, description="Title of employer/authorized representative")
    employer_last_name: Optional[str] = Field(None, description="Last Name of Employer/Authorized Representative")
    employer_first_name: Optional[str] = Field(None, description="First Name of Employer/Authorized Representative")
    employer_business_name: Optional[str] = Field(None, description="Employer's Business or Organization Name")
    employer_business_address: Optional[str] = Field(None, description="Employer's Business Address (Street, City, State, Zip)")

    # Section 3: Reverification and Rehires
    rehire_new_last_name: Optional[str] = Field(None, description="Section 3: New Last Name (if applicable)")
    rehire_new_first_name: Optional[str] = Field(None, description="Section 3: New First Name (if applicable)")
    rehire_new_middle_initial: Optional[str] = Field(None, description="Section 3: New Middle Initial (if applicable)")
    rehire_date: Optional[str] = Field(None, description="Section 3: Date of Rehire (mm/dd/yyyy) (if applicable)")
    rehire_document_title: Optional[str] = Field(None, description="Section 3: Document Title for previous expiration reverification")
    rehire_document_number: Optional[str] = Field(None, description="Section 3: Document Number for previous expiration reverification")
    rehire_document_expiration_date: Optional[str] = Field(None, description="Section 3: Expiration Date for previous expiration reverification (mm/dd/yyyy)")
    rehire_employer_signature: Optional[str] = Field(None, description="Section 3: Signature of Employer or Authorized Representative")
    rehire_employer_signature_date: Optional[str] = Field(None, description="Section 3: Date of employer signature (mm/dd/yyyy)")
    rehire_employer_name: Optional[str] = Field(None, description="Section 3: Printed Name of Employer or Authorized Representative")

# Consolidated models wrapper
class ExtractedDataModel(BaseModel):
    dispute_letter: Optional[DisputeLetterModel] = None
    drivers_license: Optional[DriversLicenseModel] = None
    utility_bill: Optional[UtilityBillModel] = None
    W2_form: Optional[W2FormModel] = Field(None, alias="W2-form")
    birth_certificate: Optional[BirthCertificateModel] = None
    form_1099: Optional[Form1099Model] = Field(None, alias="1099-form")
    cc_statement: Optional[CcStatementModel] = None
    bank_statement: Optional[BankStatementModel] = None
    earning_statement: Optional[EarningStatementModel] = None
    bankruptcy_filing: Optional[BankruptcyFilingModel] = None
    settlement_statement: Optional[SettlementStatementModel] = None
    account_inquiry_statement: Optional[AccountInquiryStatementModel] = None
    i9_form: Optional[I9FormModel] = Field(None, alias="i9-form")

class ConsolidatedResponseModel(BaseModel):
    document_class: str
    overall_confidence: float
    extracted_data: ExtractedDataModel

def dereference_schema(schema: dict) -> dict:
    """Recursively replaces all $ref references with their definitions in a JSON schema for Vertex AI."""
    defs = schema.pop("$defs", {})
    
    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                ref_key = node["$ref"].split("/")[-1]
                return resolve(defs[ref_key].copy())
            return {k: resolve(v) for k, v in node.items()}
        elif isinstance(node, list):
            return [resolve(item) for item in node]
        return node
        
    return resolve(schema)

GEMINI_CLASS_INSTRUCTIONS = {
    "i9": (
        "Specifically for the Form I-9 (Employment Eligibility Verification) document:\n"
        "You MUST look at all pages and extract the following fields. Note that the document may be the standard US Form I-9 or the CNMI Form I-9, which have slightly different layout labels. "
        "Map the fields as described below:\n\n"
        "SECTION 1 - Employee Information and Attestation:\n"
        "- employee_last_name: The last name (Family Name or Last Name) of the employee.\n"
        "- employee_first_name: The first name of the employee. Identify this field whether it is labeled as 'First Name (Given Name)' or simply 'First Name' on the form.\n"
        "- employee_middle_initial: The middle initial of the employee.\n"
        "- employee_other_names_used: Other names used by the employee. Identify this field whether it is labeled as 'Other Names Used (if any)' or 'Maiden Name' on the form.\n"
        "- employee_address: The employee's full address. Combine the street address (labeled as 'Address (Street Number and Name)' or 'Address (Street Name and Number)'), Apt number/#, City/Town/City or Town, State, and Zip Code into a single address string.\n"
        "- employee_dob: Date of birth of the employee. Identify this field whether it is labeled as 'Date of Birth (mm/dd/yyyy)' or 'Date of Birth (month/day/year)' on the form.\n"
        "- employee_ssn: Social Security Number of the employee. Identify this field whether it is labeled as 'U.S. Social Security Number' or 'Social Security #' or 'Social Security Number'.\n"
        "- employee_email: The employee's email address.\n"
        "- employee_telephone: The employee's telephone number.\n"
        "- attestation_citizen_of_us: Checkbox next to 'A citizen of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_noncitizen_national: Checkbox next to 'A noncitizen national of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_lawful_permanent_resident: Checkbox next to 'A lawful permanent resident'. Extract true if checked, otherwise false.\n"
        "- attestation_alien_authorized: Checkbox next to 'An alien authorized to work'. Extract true if checked, otherwise false.\n"
        "- alien_registration_number: Alien Registration Number / USCIS Number, if the lawful permanent resident or alien authorized checkbox is checked.\n"
        "- i94_admission_number: Form I-94 Admission Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_number: Foreign Passport Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_country: Country of Issuance for Foreign Passport.\n"
        "- employee_signature: Handwriting or text inside the employee signature box (labeled as 'Signature of Employee' or 'Employee's Signature').\n"
        "- employee_signature_date: Date next to the employee signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n\n"
        "SECTION 2 - Employer Review and Verification:\n"
        "- list_a_documents: Table of up to 3 documents listed under List A. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_b_documents: Table of documents listed under List B. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_c_documents: Table of documents listed under List C. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- employment_first_day: The employee's first day of employment. Identify this date whether it is labeled as 'The employee's first day of employment (mm/dd/yyyy)' or 'employment began (month/day/year)'.\n"
        "- employer_signature: Handwriting or text inside the employer signature box (labeled as 'Signature of Employer or Authorized Representative' or 'Employer's Signature').\n"
        "- employer_signature_date: Date next to the employer signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n"
        "- employer_title: Title of Employer or Authorized Representative.\n"
        "- employer_last_name: Last Name of the employer/representative.\n"
        "- employer_first_name: First Name of the employer/representative.\n"
        "- employer_business_name: Employer's Business or Organization Name.\n"
        "- employer_business_address: The employer's business address. Identify this field whether it is labeled as 'Employer's Business or Organization Address (Street Number and Name, City or Town, State, Zip Code)' or simply 'Employer's Business or Organization Address'.\n\n"
        "SECTION 3 - Reverification and Rehires:\n"
        "- rehire_new_last_name: Block A New Last Name (if applicable).\n"
        "- rehire_new_first_name: Block A New First Name (if applicable).\n"
        "- rehire_new_middle_initial: Block A New Middle Initial (if applicable).\n"
        "- rehire_date: Date of rehire. Identify this field whether it is labeled with format '(mm/dd/yyyy)' or '(month/day/year)'.\n"
        "- rehire_document_title: Block C Document Title for previous authorization reverification.\n"
        "- rehire_document_number: Block C Document Number.\n"
        "- rehire_document_expiration_date: Block C Expiration Date (format: mm/dd/yyyy or month/day/year).\n"
        "- rehire_employer_signature: Signature of Employer or Authorized Representative in Section 3.\n"
        "- rehire_employer_signature_date: Date next to Section 3 signature.\n"
        "- rehire_employer_name: Printed name of the employer/representative in Section 3."
    ),
    "i9_form": (
        "Specifically for the Form I-9 (Employment Eligibility Verification) document:\n"
        "You MUST look at all pages and extract the following fields. Note that the document may be the standard US Form I-9 or the CNMI Form I-9, which have slightly different layout labels. "
        "Map the fields as described below:\n\n"
        "SECTION 1 - Employee Information and Attestation:\n"
        "- employee_last_name: The last name (Family Name or Last Name) of the employee.\n"
        "- employee_first_name: The first name of the employee. Identify this field whether it is labeled as 'First Name (Given Name)' or simply 'First Name' on the form.\n"
        "- employee_middle_initial: The middle initial of the employee.\n"
        "- employee_other_names_used: Other names used by the employee. Identify this field whether it is labeled as 'Other Names Used (if any)' or 'Maiden Name' on the form.\n"
        "- employee_address: The employee's full address. Combine the street address (labeled as 'Address (Street Number and Name)' or 'Address (Street Name and Number)'), Apt number/#, City/Town/City or Town, State, and Zip Code into a single address string.\n"
        "- employee_dob: Date of birth of the employee. Identify this field whether it is labeled as 'Date of Birth (mm/dd/yyyy)' or 'Date of Birth (month/day/year)' on the form.\n"
        "- employee_ssn: Social Security Number of the employee. Identify this field whether it is labeled as 'U.S. Social Security Number' or 'Social Security #' or 'Social Security Number'.\n"
        "- employee_email: The employee's email address.\n"
        "- employee_telephone: The employee's telephone number.\n"
        "- attestation_citizen_of_us: Checkbox next to 'A citizen of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_noncitizen_national: Checkbox next to 'A noncitizen national of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_lawful_permanent_resident: Checkbox next to 'A lawful permanent resident'. Extract true if checked, otherwise false.\n"
        "- attestation_alien_authorized: Checkbox next to 'An alien authorized to work'. Extract true if checked, otherwise false.\n"
        "- alien_registration_number: Alien Registration Number / USCIS Number, if the lawful permanent resident or alien authorized checkbox is checked.\n"
        "- i94_admission_number: Form I-94 Admission Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_number: Foreign Passport Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_country: Country of Issuance for Foreign Passport.\n"
        "- employee_signature: Handwriting or text inside the employee signature box (labeled as 'Signature of Employee' or 'Employee's Signature').\n"
        "- employee_signature_date: Date next to the employee signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n\n"
        "SECTION 2 - Employer Review and Verification:\n"
        "- list_a_documents: Table of up to 3 documents listed under List A. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_b_documents: Table of documents listed under List B. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_c_documents: Table of documents listed under List C. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- employment_first_day: The employee's first day of employment. Identify this date whether it is labeled as 'The employee's first day of employment (mm/dd/yyyy)' or 'employment began (month/day/year)'.\n"
        "- employer_signature: Handwriting or text inside the employer signature box (labeled as 'Signature of Employer or Authorized Representative' or 'Employer's Signature').\n"
        "- employer_signature_date: Date next to the employer signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n"
        "- employer_title: Title of Employer or Authorized Representative.\n"
        "- employer_last_name: Last Name of the employer/representative.\n"
        "- employer_first_name: First Name of the employer/representative.\n"
        "- employer_business_name: Employer's Business or Organization Name.\n"
        "- employer_business_address: The employer's business address. Identify this field whether it is labeled as 'Employer's Business or Organization Address (Street Number and Name, City or Town, State, Zip Code)' or simply 'Employer's Business or Organization Address'.\n\n"
        "SECTION 3 - Reverification and Rehires:\n"
        "- rehire_new_last_name: Block A New Last Name (if applicable).\n"
        "- rehire_new_first_name: Block A New First Name (if applicable).\n"
        "- rehire_new_middle_initial: Block A New Middle Initial (if applicable).\n"
        "- rehire_date: Date of rehire. Identify this field whether it is labeled with format '(mm/dd/yyyy)' or '(month/day/year)'.\n"
        "- rehire_document_title: Block C Document Title for previous authorization reverification.\n"
        "- rehire_document_number: Block C Document Number.\n"
        "- rehire_document_expiration_date: Block C Expiration Date (format: mm/dd/yyyy or month/day/year).\n"
        "- rehire_employer_signature: Signature of Employer or Authorized Representative in Section 3.\n"
        "- rehire_employer_signature_date: Date next to Section 3 signature.\n"
        "- rehire_employer_name: Printed name of the employer/representative in Section 3."
    ),
    "i9-form": (
        "Specifically for the Form I-9 (Employment Eligibility Verification) document:\n"
        "CRITICAL FORMATTING INSTRUCTION: For all extracted fields, extract only the actual handwritten or typed text. Do NOT include form boilerplate text, repeating underscores (e.g. '_ _ _ _'), hyphens, or blank filler lines. If a field contains only empty lines or underscores, set it to null.\n"
        "You MUST look at all pages and extract the following fields. Note that the document may be the standard US Form I-9 or the CNMI Form I-9, which have slightly different layout labels. "
        "Map the fields as described below:\n\n"
        "SECTION 1 - Employee Information and Attestation:\n"
        "- employee_last_name: The last name (Family Name or Last Name) of the employee.\n"
        "- employee_first_name: The first name of the employee. Identify this field whether it is labeled as 'First Name (Given Name)' or simply 'First Name' on the form.\n"
        "- employee_middle_initial: The middle initial of the employee.\n"
        "- employee_other_names_used: Other names used by the employee. Identify this field whether it is labeled as 'Other Names Used (if any)' or 'Maiden Name' on the form.\n"
        "- employee_address: The employee's full address. Combine the street address (labeled as 'Address (Street Number and Name)' or 'Address (Street Name and Number)'), Apt number/#, City/Town/City or Town, State, and Zip Code into a single address string.\n"
        "- employee_dob: Date of birth of the employee. Identify this field whether it is labeled as 'Date of Birth (mm/dd/yyyy)' or 'Date of Birth (month/day/year)' on the form.\n"
        "- employee_ssn: Social Security Number of the employee. Identify this field whether it is labeled as 'U.S. Social Security Number' or 'Social Security #' or 'Social Security Number'.\n"
        "- employee_email: The employee's email address.\n"
        "- employee_telephone: The employee's telephone number.\n"
        "- attestation_citizen_of_us: Checkbox next to 'A citizen of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_noncitizen_national: Checkbox next to 'A noncitizen national of the United States'. Extract true if checked, otherwise false.\n"
        "- attestation_lawful_permanent_resident: Checkbox next to 'A lawful permanent resident'. Extract true if checked, otherwise false.\n"
        "- attestation_alien_authorized: Checkbox next to 'An alien authorized to work'. Extract true if checked, otherwise false.\n"
        "- alien_registration_number: Alien Registration Number / USCIS Number, if the lawful permanent resident or alien authorized checkbox is checked.\n"
        "- i94_admission_number: Form I-94 Admission Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_number: Foreign Passport Number, if the alien authorized checkbox is checked.\n"
        "- foreign_passport_country: Country of Issuance for Foreign Passport.\n"
        "- employee_signature: Handwriting or text inside the employee signature box (labeled as 'Signature of Employee' or 'Employee's Signature').\n"
        "- employee_signature_date: Date next to the employee signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n\n"
        "SECTION 2 - Employer Review and Verification:\n"
        "- list_a_documents: Table of up to 3 documents listed under List A. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_b_documents: Table of documents listed under List B. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- list_c_documents: Table of documents listed under List C. For each, extract document_title, issuing_authority, document_number, and expiration_date.\n"
        "- employment_first_day: The employee's first day of employment. Identify this date whether it is labeled as 'The employee's first day of employment (mm/dd/yyyy)' or 'employment began (month/day/year)'.\n"
        "- employer_signature: Handwriting or text inside the employer signature box (labeled as 'Signature of Employer or Authorized Representative' or 'Employer's Signature').\n"
        "- employer_signature_date: Date next to the employer signature (labeled as 'Date (mm/dd/yyyy)' or 'Date (month/day/year)').\n"
        "- employer_title: Title of Employer or Authorized Representative.\n"
        "- employer_last_name: Last Name of the employer/representative.\n"
        "- employer_first_name: First Name of the employer/representative.\n"
        "- employer_business_name: Employer's Business or Organization Name.\n"
        "- employer_business_address: The employer's business address. Identify this field whether it is labeled as 'Employer's Business or Organization Address (Street Number and Name, City or Town, State, Zip Code)' or simply 'Employer's Business or Organization Address'.\n\n"
        "SECTION 3 - Reverification and Rehires:\n"
        "- rehire_new_last_name: Block A New Last Name (if applicable).\n"
        "- rehire_new_first_name: Block A New First Name (if applicable).\n"
        "- rehire_new_middle_initial: Block A New Middle Initial (if applicable).\n"
        "- rehire_date: Date of rehire. Identify this field whether it is labeled with format '(mm/dd/yyyy)' or '(month/day/year)'.\n"
        "- rehire_document_title: Block C Document Title for previous authorization reverification.\n"
        "- rehire_document_number: Block C Document Number.\n"
        "- rehire_document_expiration_date: Block C Expiration Date (format: mm/dd/yyyy or month/day/year).\n"
        "- rehire_employer_signature: Signature of Employer or Authorized Representative in Section 3.\n"
        "- rehire_employer_signature_date: Date next to Section 3 signature.\n"
        "- rehire_employer_name: Printed name of the employer/representative in Section 3."
    ),
    "dispute_letter": (
        "Specifically for dispute letters:\n"
        "Extract the sender_name, sender_address, sender_dob, sender_ssn, recipient_name, recipient_address, letter_date, subject, letter_body verbatim.\n"
        "For disputed_items, parse the letter text to identify each item/account disputed. Extract item_type, account_number, information_reported, and dispute_reason."
    )
}

TEMPLATE_TO_MODEL_MAP = {
    "dispute_letter": ("dispute_letter", DisputeLetterModel, None),
    "drivers_license": ("drivers_license", DriversLicenseModel, None),
    "utility_bill": ("utility_bill", UtilityBillModel, None),
    "w2_form": ("W2_form", W2FormModel, "W2-form"),
    "w2-form": ("W2_form", W2FormModel, "W2-form"),
    "birth_certificate": ("birth_certificate", BirthCertificateModel, None),
    "form_1099": ("form_1099", Form1099Model, "1099-form"),
    "1099-form": ("form_1099", Form1099Model, "1099-form"),
    "cc_statement": ("cc_statement", CcStatementModel, None),
    "bank_statement": ("bank_statement", BankStatementModel, None),
    "earning_statement": ("earning_statement", EarningStatementModel, None),
    "bankruptcy_filing": ("bankruptcy_filing", BankruptcyFilingModel, None),
    "settlement_statement": ("settlement_statement", SettlementStatementModel, None),
    "account_inquiry_statement": ("account_inquiry_statement", AccountInquiryStatementModel, None),
    "i9": ("i9_form", I9FormModel, "i9-form"),
    "i9_form": ("i9_form", I9FormModel, "i9-form"),
    "i9-form": ("i9_form", I9FormModel, "i9-form"),
}

def clean_schema_for_vertex(schema: dict) -> dict:
    """Recursively resolves Pydantic anyOf fields and strips title/default for Vertex AI responseSchema compatibility."""
    if not isinstance(schema, dict):
        return schema
        
    cleaned = {}
    for k, v in schema.items():
        if k == "anyOf":
            non_null_types = [item for item in v if item.get("type") != "null" and item.get("type") is not None]
            if not non_null_types:
                non_null_types = [item for item in v if "$ref" in item or "type" in item or "properties" in item]
            
            if non_null_types:
                resolved = clean_schema_for_vertex(non_null_types[0])
                if isinstance(resolved, dict):
                    cleaned.update(resolved)
                else:
                    return resolved
            else:
                cleaned["type"] = "string"
            continue
            
        if k in ["title", "default"]:
            continue
            
        if isinstance(v, dict):
            cleaned[k] = clean_schema_for_vertex(v)
        elif isinstance(v, list):
            cleaned[k] = [clean_schema_for_vertex(item) for item in v]
        else:
            cleaned[k] = v
            
    if isinstance(cleaned, dict) and cleaned.get("type") == "string":
        desc = cleaned.get("description", "")
        warning = " Extract only actual typed or handwritten text. Do NOT include printed underlines, repeating underscores (e.g. '_ _ _'), or blank filler lines. If blank, set to null."
        if warning not in desc:
            cleaned["description"] = (desc + warning).strip()
            
    return cleaned

# ======================================================================================
# SECTION 1: Configuration (Injected via Environment Variables)
# ======================================================================================
PROJECT_ID = os.environ.get("GCP_PROJECT_ID", "vertexai-l300-capstone")
LOCATION = os.environ.get("DOCAI_LOCATION", "us")

# GCS buckets
REVIEW_BUCKET_NAME = os.environ.get("REVIEW_BUCKET_NAME", "efx-docx-review-121190797389") 

# BigQuery details
BQ_DATASET = os.environ.get("BQ_DATASET", "docx_dataset")
BQ_TABLE = os.environ.get("BQ_TABLE", "extraction_ledger")

# Confidence threshold for routing to human review
CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.90"))

# ======================================================================================
# SECTION 2: GCP Client Initialization
# ======================================================================================
storage_client = storage.Client()
bigquery_client = bigquery.Client()

def get_docai_client():
    return documentai.DocumentProcessorServiceClient(
        client_options={"api_endpoint": f"{LOCATION}-documentai.googleapis.com"}
    )

# ======================================================================================
# HELPER: Get Mime Type from File Extension
# ======================================================================================
def get_mime_type(filename):
    ext = filename.split('.')[-1].lower()
    if ext == 'pdf':
        return 'application/pdf'
    elif ext == 'png':
        return 'image/png'
    elif ext in ['jpg', 'jpeg']:
        return 'image/jpeg'
    elif ext in ['tif', 'tiff']:
        return 'image/tiff'
    return 'application/pdf'

def split_tiff_into_page_parts(file_content: bytes) -> list[dict]:
    """Splits a multi-page TIFF file into individual page parts (PNG) for multimodal Gemini input."""
    import io
    from PIL import Image, ImageSequence
    import base64
    
    parts = []
    try:
        img = Image.open(io.BytesIO(file_content))
        for idx, frame in enumerate(ImageSequence.Iterator(img)):
            png_buf = io.BytesIO()
            frame.save(png_buf, format="PNG")
            base64_data = base64.b64encode(png_buf.getvalue()).decode('utf-8')
            parts.append({
                "inlineData": {
                    "mimeType": "image/png",
                    "data": base64_data
                }
            })
    except Exception as e:
        print(f"Error splitting TIFF pages: {e}")
        base64_data = base64.b64encode(file_content).decode('utf-8')
        parts.append({
            "inlineData": {
                "mimeType": "image/tiff",
                "data": base64_data
            }
        })
    return parts

# ======================================================================================
# TRACK 1: Gemini REST API Extractor (With Controlled Generation Schema)
# ======================================================================================
def call_gemini_extraction(project_id, location, file_content, mime_type, template_type):
    credentials, project = google.auth.default()
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    token = credentials.token

    # Route to U.S. multi-region Representative Endpoint if location is 'us'
    if location == "us":
        url = f"https://aiplatform.us.rep.googleapis.com/v1/projects/{project_id}/locations/us/publishers/google/models/gemini-3.5-flash:generateContent"
    else:
        url = f"https://{location}-aiplatform.googleapis.com/v1/projects/{project_id}/locations/{location}/publishers/google/models/gemini-3.5-flash:generateContent"

    norm_key = template_type.lower().strip()
    class_instruction = GEMINI_CLASS_INSTRUCTIONS.get(norm_key, "")

    prompt = f"""
You are an expert document entity extraction specialist. Given a document, your task is to extract all standard key-value pair entities, text fields, lists, and tables found in it.

Important Instructions:
1. The document may be a single-page document or a multi-page document package containing multiple page-level classes.
2. You MUST follow the JSON schema constraint exactly during the extraction. Match the extracted fields into their corresponding sub-document object keys inside `extracted_data`.
3. The extracted values MUST only include raw text found verbatim in the document.
4. Do NOT normalize or format any entity value (e.g., keep formatting, trailing text, or masking as is).
5. If a field is present in the schema but not found in the page, set its value to null. Do NOT omit properties from the returned JSON; set them to null.

{class_instruction}
"""

    if norm_key in TEMPLATE_TO_MODEL_MAP:
        field_name, model_class, alias = TEMPLATE_TO_MODEL_MAP[norm_key]
        doc_class_key = alias if alias else field_name
        
        # 1. Fetch registered custom fields for this document class from BigQuery bypassed for stable baseline
        extended_model_class = model_class
        # custom_fields = []
        # try:
        #     registry_table_fq = f"`{project_id}.{BQ_DATASET}.custom_fields_registry`"
        #     query = f"SELECT field_name FROM {registry_table_fq} WHERE document_class = @doc_class AND extraction_source = 'Gemini'"
        #     job_config = bigquery.QueryJobConfig(
        #         query_parameters=[
        #             bigquery.ScalarQueryParameter("doc_class", "STRING", doc_class_key)
        #         ],
        #         use_query_cache=False
        #     )
        #     rows = list(bigquery_client.query(query, job_config=job_config))
        #     custom_fields = [r["field_name"] for r in rows]
        # except Exception as e:
        #     print(f"Custom fields registry table query skipped/failed (normal if empty/new): {e}")
        #
        # # 2. Dynamically subclass the model to include custom fields if found
        # if custom_fields:
        #     sub_annotations = {cf: Optional[str] for cf in custom_fields}
        #     sub_dict_fields = {cf: Field(None, description=f"Custom field: {cf}") for cf in custom_fields}
        #     
        #     model_annotations = getattr(model_class, '__annotations__', {})
        #     new_annotations = {**model_annotations, **sub_annotations}
        #     
        #     extended_namespace = {'__annotations__': new_annotations, **sub_dict_fields}
        #     extended_model_class = type(f"Dynamic_{model_class.__name__}", (model_class,), extended_namespace)
        # else:
        #     extended_model_class = model_class

        # 3. Build dynamic ExtractedDataModel with only this field to prevent schema complexity 400 error
        annotations = {field_name: Optional[extended_model_class]}
        dict_fields = {field_name: Field(None, alias=alias) if alias else None}
        namespace = {'__annotations__': annotations, **dict_fields}
        DynamicExtractedDataModel = type('DynamicExtractedDataModel', (BaseModel,), namespace)
        
        class DynamicConsolidatedResponseModel(BaseModel):
            document_class: str
            overall_confidence: float
            extracted_data: DynamicExtractedDataModel
            
        raw_schema = DynamicConsolidatedResponseModel.model_json_schema(by_alias=True)
    else:
        # Fallback to the full consolidated model if unknown
        raw_schema = ConsolidatedResponseModel.model_json_schema(by_alias=True)
        
    response_schema = dereference_schema(raw_schema)
    response_schema = clean_schema_for_vertex(response_schema)

    # Prepare multimodal parts based on mime type
    parts = []
    if "tiff" in mime_type.lower():
        parts = split_tiff_into_page_parts(file_content)
    else:
        # Default single part (e.g. PDF)
        base64_data = base64.b64encode(file_content).decode('utf-8')
        parts.append({
            "inlineData": {
                "mimeType": mime_type,
                "data": base64_data
            }
        })
        
    # Append the prompt text part
    parts.append({
        "text": prompt
    })

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": parts
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
            "temperature": 1.0,
            "topP": 0.95,
            "maxOutputTokens": 65535,
            "thinkingConfig": {
                "thinkingBudget": 2048
            }
        },
        "safetySettings": [
            {
                "category": "HARM_CATEGORY_HATE_SPEECH",
                "threshold": "BLOCK_NONE"
            },
            {
                "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                "threshold": "BLOCK_NONE"
            },
            {
                "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                "threshold": "BLOCK_NONE"
            },
            {
                "category": "HARM_CATEGORY_HARASSMENT",
                "threshold": "BLOCK_NONE"
            }
        ]
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req) as response:
            res_data = response.read().decode('utf-8')
            response_json = json.loads(res_data)
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8')
        print(f"Vertex AI API HTTPError 400 Response Body: {error_body}")
        raise e
        
    candidates = response_json.get("candidates", [])
    if not candidates:
        raise ValueError(f"No response candidates from Gemini API. Full response: {response_json}")
    
    first_candidate = candidates[0]
    finish_reason = first_candidate.get("finishReason")
    if finish_reason and finish_reason != "STOP":
        print(f"WARNING: Gemini API execution stopped unexpectedly. Finish reason: {finish_reason}. Full candidate: {first_candidate}")
        raise ValueError(f"Gemini API execution stopped unexpectedly. Finish reason: {finish_reason}")
        
    content = first_candidate.get("content", {})
    parts = content.get("parts", [])
    if not parts or "text" not in parts[0]:
        print(f"WARNING: No text part found in response candidate. Candidate: {first_candidate}")
        raise ValueError("No text part found in response candidate")
        
    text = parts[0]["text"].strip()
    parsed_json = json.loads(text)
    
    if norm_key in TEMPLATE_TO_MODEL_MAP:
        validated = DynamicConsolidatedResponseModel.model_validate(parsed_json)
        return validated.model_dump(mode="json", by_alias=True)
    else:
        validated = ConsolidatedResponseModel.model_validate(parsed_json)
        return validated.model_dump(mode="json", by_alias=True)

# ======================================================================================
# TRACK 2 HELPERS: Dynamic Custom Extractor Provisioning
# ======================================================================================
def get_or_create_processor(project_id, location, class_name) -> str:
    """
    Resolves the GenAI Custom Extractor processor name for a class.
    Returns: processor_resource_name
    """
    docai_client = get_docai_client()
    parent = f"projects/{project_id}/locations/{location}"
    display_name = f"DoCX-{class_name}"
    
    # 1. Search for existing processor
    try:
        request = documentai.ListProcessorsRequest(parent=parent)
        page_result = docai_client.list_processors(request=request)
        for processor in page_result:
            if processor.type_ == "CUSTOM_EXTRACTION_PROCESSOR" and processor.display_name == display_name:
                print(f"Found existing Custom Extractor processor for class '{class_name}': {processor.name}")
                return processor.name
    except Exception as e:
        print(f"Error listing processors: {e}")

    # 2. Create new Custom Extractor if not found
    try:
        print(f"Creating new GenAI Custom Extractor processor for class '{class_name}'...")
        processor_body = documentai.Processor(
            type_="CUSTOM_EXTRACTION_PROCESSOR",
            display_name=display_name
        )
        created_processor = docai_client.create_processor(parent=parent, processor=processor_body)
        
        # Automatically configure Google-managed dataset to clear the Console configuration warning
        try:
            print(f"Configuring dataset for processor '{display_name}'...")
            dataset_client = documentai_v1beta3.DocumentServiceClient()
            dataset_name = f"{created_processor.name}/dataset"
            dataset = documentai_v1beta3.Dataset(
                name=dataset_name,
                unmanaged_dataset_config=documentai_v1beta3.Dataset.UnmanagedDatasetConfig()
            )
            from google.protobuf.field_mask_pb2 import FieldMask
            dataset_client.update_dataset(
                dataset=dataset,
                update_mask=FieldMask(paths=["unmanaged_dataset_config"])
            )
        except Exception as ds_err:
            print(f"Non-blocking error configuring dataset: {ds_err}")
            
        return created_processor.name
    except Exception as e:
        print(f"Error creating processor: {e}")
        raise e

def get_generator_parent_schema(project_id, location) -> str:
    """
    Finds or creates a dummy location-level schema to act as the REST parent.
    """
    credentials, project = google.auth.default()
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    token = credentials.token

    # 1. Try to list schemas in the location
    url = f"https://{location}-documentai.googleapis.com/v1/projects/{project_id}/locations/{location}/schemas"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req) as response:
            res_json = json.loads(response.read().decode('utf-8'))
            schemas = res_json.get("schemas", [])
            if schemas:
                print(f"Using existing location-level parent schema for generation: {schemas[0]['name']}")
                return schemas[0]["name"]
    except Exception as e:
        print(f"Error listing schemas: {e}")

    # 2. If no schemas exist, create a dummy schema resource once
    payload = {
        "displayName": "DoCX-shared-schema-generator"
    }
    req_create = urllib.request.Request(
        url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        method="POST"
    )
    try:
        print("Creating dummy generator parent schema...")
        with urllib.request.urlopen(req_create) as response:
            res_json = json.loads(response.read().decode('utf-8'))
            print(f"Successfully created dummy parent schema resource: {res_json['name']}")
            return res_json["name"]
    except Exception as e:
        print(f"Error creating dummy schema: {e}")
        raise e

def get_sliced_document_bytes(original_bytes: bytes, page_numbers: list[int], mime_type: str) -> bytes:
    """Slices a TIFF or PDF package down to only the page numbers requested (1-indexed)."""
    if not page_numbers:
        return original_bytes
        
    if "tiff" in mime_type.lower():
        import io
        from PIL import Image, ImageSequence
        try:
            img = Image.open(io.BytesIO(original_bytes))
            frames = []
            for idx, frame in enumerate(ImageSequence.Iterator(img)):
                if (idx + 1) in page_numbers:
                    frames.append(frame.copy())
            if not frames:
                return original_bytes
                
            out_buf = io.BytesIO()
            frames[0].save(out_buf, format="TIFF", save_all=True, append_images=frames[1:])
            return out_buf.getvalue()
        except Exception as e:
            print(f"Error slicing TIFF file: {e}")
            return original_bytes
            
    # For PDFs, since the splitter is mostly running on TIFFs, we return original
    return original_bytes

def generate_and_save_schema(project_id, location, processor_name, file_content, mime_type, class_name):
    """
    Generates a schema using the foundational model and updates the processor's dataset schema.
    """
    credentials, project = google.auth.default()
    auth_req = google.auth.transport.requests.Request()
    credentials.refresh(auth_req)
    token = credentials.token

    # 1. Fetch parent schema resource for REST generator
    parent_schema_path = get_generator_parent_schema(project_id, location)
    
    # Class-specific prompts to guide the dynamic schema generation
    rule = (
        "Ground Rule: You MUST create an entity type in the schema for every single field listed below, "
        "even if the field is empty, blank, or has no value in the sample document. Do not omit any field. "
        "Schema fields to create: "
    )
    class_prompts = {
        "dispute_letter": rule + (
            "sender_name, sender_address, sender_dob, sender_ssn, recipient_name, recipient_address, "
            "letter_date, subject, letter_body (full text body paragraph), and disputed_items "
            "(nested table/list containing item_type (e.g. Primary Consumer PII, Former Name, Trade Account, Bankruptcy), "
            "account_number (e.g. FEF3, DE323, or 1632037979569), information_reported, and dispute_reason)."
        ),
        "drivers_license": rule + (
            "license_number, full_name, address, date_of_birth, sex, height, eye_color, "
            "issue_date, expiration_date, restrictions, endorsements, class, and issuing_state."
        ),
        "utility_bill": rule + (
            "provider_name, provider_address, billing_date, statement_date, account_number, "
            "customer_name, service_address, billing_address, total_amount_due, payment_due_date, "
            "previous_balance, payments_received, new_charges, and service_period."
        ),
        "W2-form": rule + (
            "employee_name, employee_ssn, employee_address, employer_name, employer_address, "
            "employer_ein, tax_year, wages_tips_compensation (Box 1), federal_income_tax_withheld (Box 2), "
            "social_security_wages (Box 3), social_security_tax_withheld (Box 4), medicare_wages_tips (Box 5), "
            "medicare_tax_withheld (Box 6), employer_state_id (Box 15), state_wages (Box 16), "
            "and state_income_tax_withheld (Box 17)."
        ),
        "birth_certificate": rule + (
            "person_full_name, date_of_birth, place_of_birth, gender, "
            "father_full_name, father_place_of_birth, mother_full_name, mother_place_of_birth, "
            "certificate_number, registration_date, registrar_name, and current_residential_address."
        ),
        "1099-form": rule + (
            "payer_name, payer_address, payer_tin, recipient_name, recipient_address, recipient_tin, "
            "tax_year, nonemployee_compensation (Box 1), federal_tax_withheld (Box 4), state_wages, "
            "and state_tax_withheld."
        ),
        "cc_statement": rule + (
            "issuer_name, issuer_address, recipient_name, recipient_address, card_number, card_type, "
            "billing_address, statement_date, payment_due_date, credit_limit, available_credit, "
            "previous_balance, payments_and_credits, purchases_and_other_charges, cash_advances, fees, "
            "interest_charges, new_balance, minimum_payment_due, and transaction_history (nested table "
            "containing date, description, reference_number, and amount)."
        ),
        "bank_statement": rule + (
            "bank_name, bank_address, account_number, account_type, customer_name, statement_period_start, "
            "statement_period_end, starting_balance, deposits, withdrawals, ending_balance, "
            "interest_earned, and fees_charged."
        ),
        "earning_statement": rule + (
            "employer_name, employer_address, employee_name, employee_address, employee_ssn, "
            "pay_period_start, pay_period_end, pay_date, gross_wages_current, gross_wages_ytd, net_pay_current, "
            "net_pay_ytd, federal_tax_withheld, social_security_tax_withheld, medicare_tax_withheld, "
            "state_tax_withheld, and deduction_details."
        ),
        "bankruptcy_filing": rule + (
            "court_name, case_number, debtor_name, debtor_address, joint_debtor_name, "
            "filing_date, chapter_number, trustee_name, trustee_address, attorney_name (look for the name under "
            "\"The case was filed by the debtor's attorney:\", e.g. Arthur T. Testman), attorney_address, "
            "attorney_phone, total_assets, total_liabilities, status_of_meeting_of_creditors, and "
            "full_document_text (the complete narrative text paragraphs of the bankruptcy notice)."
        ),
        "settlement_statement": rule + (
            "borrower_name, seller_name, lender_name, property_address, settlement_agent, "
            "settlement_date, purchase_price, loan_amount, earnest_money_deposit, closing_costs, "
            "due_to_close, seller_proceeds, account_number, original_debt_balance, "
            "settlement_payment_received, forgiven_balance, current_balance, and account_activity "
            "(nested table containing date, description, reference_number, and amount)."
        ),
        "account_inquiry_statement": rule + (
            "creditor_name, account_number, account_holder_name, status, balance, credit_limit, "
            "high_balance, opening_date, past due_amount, payment_history, inquiry_type, reported_balance, "
            "valid_debt_found, and system_investigation_log (nested table containing date, description, "
            "investigator_id, and balance_impact)."
        ),
        "I9": rule + (
            "employee_last_name, employee_first_name, employee_middle_initial, employee_other_names_used, "
            "employee_address, employee_dob, employee_ssn, employee_email, employee_telephone, "
            "attestation_citizen_of_us (extract 'true' if the checkbox next to 'A citizen of the United States' is checked/marked with an X or checkmark, otherwise 'false'), "
            "attestation_noncitizen_national (extract 'true' if the checkbox next to 'A noncitizen national of the United States' is checked/marked, otherwise 'false'), "
            "attestation_lawful_permanent_resident (extract 'true' if the checkbox next to 'A lawful permanent resident' is checked/marked, otherwise 'false'), "
            "attestation_alien_authorized (extract 'true' if the checkbox next to 'An alien authorized to work' is checked/marked, otherwise 'false'), "
            "alien_registration_number, i94_admission_number, foreign_passport_number, foreign_passport_country, "
            "employee_signature (extract text/name present in signature box), employee_signature_date, "
            "list_a_document_title, list_a_issuing_authority, list_a_document_number, list_a_expiration_date, "
            "list_b_document_title, list_b_issuing_authority, list_b_document_number, list_b_expiration_date, "
            "list_c_document_title, list_c_issuing_authority, list_c_document_number, list_c_expiration_date, "
            "employment_first_day, employer_signature, employer_signature_date, employer_title, "
            "employer_last_name, employer_first_name, employer_business_name, employer_business_address, "
            "rehire_new_last_name, rehire_new_first_name, rehire_new_middle_initial, rehire_date, "
            "rehire_document_title, rehire_document_number, rehire_document_expiration_date, "
            "rehire_employer_signature, rehire_employer_signature_date, rehire_employer_name."
        )
    }
    
    prompt = class_prompts.get(
        class_name, 
        "Extract all key-value pair entities, text fields, checkboxes, and tables found in this document. Ground rule: you must extract everything."
    )
    
    # 2. Generate Schema Version (REST API)
    url_generate = f"https://{location}-documentai.googleapis.com/v1/{parent_schema_path}/schemaVersions:generate"
    base64_data = base64.b64encode(file_content).decode('utf-8')

    payload_generate = {
        "generateSchemaVersionParams": {
            "prompt": prompt
        },
        "rawDocuments": {
            "documents": [
                {
                    "content": base64_data,
                    "mimeType": mime_type
                }
            ]
        }
    }

    req_generate = urllib.request.Request(
        url_generate,
        data=json.dumps(payload_generate).encode('utf-8'),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        },
        method="POST"
    )

    try:
        print(f"Generating dynamic schema structure for Custom Extractor...")
        with urllib.request.urlopen(req_generate) as response:
            res_data = response.read().decode('utf-8')
            response_json = json.loads(res_data)
            generated_schema_version = response_json.get("schemaVersion", {})
            schema_dict = generated_schema_version.get("schema", {})
    except urllib.error.HTTPError as e:
        error_body = e.read().decode('utf-8')
        print(f"REST generate schema version HTTPError response body: {error_body}")
        raise e

    # 3. Update the processor's active dataset schema using DocumentServiceClient
    from google.protobuf.field_mask_pb2 import FieldMask
    
    processor_id = processor_name.split('/')[-1]
    dataset_client = documentai_v1beta3.DocumentServiceClient()
    dataset_schema_name = f"projects/{project_id}/locations/{location}/processors/{processor_id}/dataset/datasetSchema"
    
    try:
        print(f"Retrieving current dataset schema for processor: {processor_id}...")
        existing_dataset_schema = dataset_client.get_dataset_schema(name=dataset_schema_name)
        
        print(f"Writing generated entityTypes into dataset schema...")
        document_schema_obj = documentai_v1beta3.DocumentSchema.from_json(json.dumps(schema_dict))
        existing_dataset_schema.document_schema = document_schema_obj
        
        dataset_client.update_dataset_schema(
            dataset_schema=existing_dataset_schema,
            update_mask=FieldMask(paths=["document_schema"])
        )
        print("Processor dataset schema successfully updated.")
    except Exception as e:
        print(f"Error updating dataset schema for processor '{processor_id}': {e}")
        raise e

# ======================================================================================
# SECTION 3: Main Cloud Function Handler
# ======================================================================================
@functions_framework.cloud_event
def process_docx(cloud_event):
    """
    Processes a document with either Gemini or Custom Splitter, loads the extracted data into BigQuery.
    """
    data = cloud_event.data
    input_bucket_name = data["bucket"]
    file_name = data["name"]
    
    print(f"File '{file_name}' uploaded to bucket '{input_bucket_name}'. Starting processing.")

    if not (PROJECT_ID and BQ_DATASET and BQ_TABLE):
        print("❌ Error: Missing environment variables.")
        return

    # 1. Parse filename to identify extraction track and metadata
    # Format: {timestamp}_{track}_{template}_{bu}_{original_name}
    parts = file_name.split('_')
    track = "DocAI"
    template_type = "Quotes & Renewal"
    
    if len(parts) >= 3:
        track = parts[1]
        template_type = parts[2].replace('-', ' ')
        
    print(f"Extraction track: {track}, Template type: {template_type}")

    # 2. Read the document file from GCS
    source_bucket = storage_client.bucket(input_bucket_name)
    source_blob = source_bucket.blob(file_name)
    file_content = source_blob.download_as_bytes()
    mime_type = get_mime_type(file_name)
    
    row_to_insert = {
        "document_name": file_name,
        "processed_timestamp": datetime.now(timezone.utc).isoformat(),
        "extraction_source": track,
        "document_class": template_type
    }

    if track == "Gemini":
        try:
            print("Invoking Gemini 3.5 Flash Extractor with Controlled Generation...")
            extraction_result = call_gemini_extraction(PROJECT_ID, LOCATION, file_content, mime_type, template_type)
            
            row_to_insert["overall_confidence"] = float(extraction_result.get("overall_confidence", 0.90))
            extracted_data = extraction_result.get("extracted_data", {})
            row_to_insert["extracted_json_raw"] = json.dumps(extracted_data)
            row_to_insert["line_item"] = []
            row_to_insert["line_item2"] = []
            
        except Exception as e:
            print(f"Error calling Gemini Extractor: {e}")
            return
    else:
        # Call Document AI Custom Splitter Track
        docai_client = get_docai_client()
        splitter_processor = f"projects/{PROJECT_ID}/locations/{LOCATION}/processors/40936b4973c95d38/processorVersions/pretrained-splitter-v1.5-2025-07-14"
        
        raw_document = documentai.RawDocument(content=file_content, mime_type=mime_type)
        request = documentai.ProcessRequest(name=splitter_processor, raw_document=raw_document)
        
        try:
            print(f"Invoking Custom Splitter: {splitter_processor}...")
            result = docai_client.process_document(request=request)
            document = result.document
        except Exception as e:
            print(f"Error calling Document AI Custom Splitter for '{file_name}': {e}")
            return

        nested_extractions = {}
        total_confidence = 0
        entity_count = 0
        
        # Loop through splitter entities (each represents a document class chunk)
        for i, entity in enumerate(document.entities):
            doc_class = entity.type_
            confidence = entity.confidence
            
            # Fetch page ranges from anchor refs
            page_numbers = []
            if entity.page_anchor and entity.page_anchor.page_refs:
                for page_ref in entity.page_anchor.page_refs:
                    page_numbers.append(int(page_ref.page or 0) + 1)
            
            # 1. Resolve or Create the custom extractor processor for this class
            try:
                processor_name = get_or_create_processor(PROJECT_ID, LOCATION, doc_class)
            except Exception as e:
                print(f"Skipping extraction for class '{doc_class}' due to provisioning error: {e}")
                continue

            # 2. Call process_document targeting only the specific page numbers
            print(f"Extracting entities from class '{doc_class}' on pages {page_numbers}...")
            process_options = documentai.ProcessOptions(
                individual_page_selector=documentai.ProcessOptions.IndividualPageSelector(
                    pages=page_numbers
                )
            )
            # Use the pretrained foundational model version (v1.5 stable)
            processor_version = f"{processor_name}/processorVersions/pretrained-foundation-model-v1.5-2025-05-05"
            
            request_extract = documentai.ProcessRequest(
                name=processor_version,
                raw_document=raw_document,
                process_options=process_options
            )
            
            try:
                response_extract = docai_client.process_document(request=request_extract)
                doc_extract = response_extract.document
            except Exception as e:
                if "empty schema" in str(e).lower() or "has no schema" in str(e).lower() or "at least one entity type" in str(e).lower():
                    print(f"Processor '{doc_class}' has an empty schema. Triggering schema generation on the fly...")
                    try:
                        sliced_bytes = get_sliced_document_bytes(file_content, page_numbers, mime_type)
                        generate_and_save_schema(PROJECT_ID, LOCATION, processor_name, sliced_bytes, mime_type, doc_class)
                        # Retry extraction
                        response_extract = docai_client.process_document(request=request_extract)
                        doc_extract = response_extract.document
                    except Exception as retry_err:
                        print(f"Retry extraction failed for class '{doc_class}' after generating schema: {retry_err}")
                        continue
                else:
                    print(f"Error extracting fields for class '{doc_class}': {e}")
                    continue

            # Build list of extracted fields, supporting nested properties/tables
            class_fields = {}
            for sub_entity in doc_extract.entities:
                if sub_entity.properties:
                    # It is a nested row/structure (e.g. table entry)
                    row_data = {}
                    for prop in sub_entity.properties:
                        row_data[prop.type_] = prop.mention_text
                    
                    # Store as a repeated list of entries
                    if sub_entity.type_ not in class_fields:
                        class_fields[sub_entity.type_] = []
                    class_fields[sub_entity.type_].append(row_data)
                else:
                    class_fields[sub_entity.type_] = {
                        "value": sub_entity.mention_text,
                        "confidence": float(sub_entity.confidence)
                    }
            
            # Populate any missing fields from active dataset schema as blank values to preserve UI schema representation
            try:
                dataset_client = documentai_v1beta3.DocumentServiceClient()
                dataset_schema_name = f"projects/{PROJECT_ID}/locations/{LOCATION}/processors/{processor_name.split('/')[-1]}/dataset/datasetSchema"
                dataset_schema = dataset_client.get_dataset_schema(name=dataset_schema_name)
                
                root_entity = None
                for et in dataset_schema.document_schema.entity_types:
                    if et.name == "custom_extraction_document_type":
                        root_entity = et
                        break
                
                if root_entity and root_entity.properties:
                    for prop in root_entity.properties:
                        if prop.name not in class_fields:
                            # Verify if value type is a sub-table
                            is_table = False
                            for et in dataset_schema.document_schema.entity_types:
                                if et.name == prop.value_type and et.properties:
                                    is_table = True
                                    break
                            
                            if is_table:
                                class_fields[prop.name] = []
                            else:
                                class_fields[prop.name] = {
                                    "value": "",
                                    "confidence": 1.0
                                }
            except Exception as schema_err:
                print(f"Non-blocking error populating blank schema defaults: {schema_err}")
            
            # Nest under the document class
            nested_extractions[doc_class] = class_fields
                
            total_confidence += confidence
            entity_count += 1
                
        row_to_insert["overall_confidence"] = (total_confidence / entity_count) if entity_count > 0 else 1.0
        row_to_insert["extracted_json_raw"] = json.dumps(nested_extractions)
        row_to_insert["line_item"] = []
        row_to_insert["line_item2"] = []

    overall_conf = row_to_insert["overall_confidence"]
    row_to_insert["needs_review"] = overall_conf < CONFIDENCE_THRESHOLD

    if row_to_insert["needs_review"]:
        print(f"Document '{file_name}' needs review. Copying to review bucket: {REVIEW_BUCKET_NAME}...")
        try:
            source_bucket = storage_client.bucket(input_bucket_name)
            source_blob = source_bucket.blob(file_name)
            review_bucket = storage_client.bucket(REVIEW_BUCKET_NAME)
            source_bucket.copy_blob(source_blob, review_bucket, file_name)
            print(f"Successfully copied '{file_name}' to review bucket.")
        except Exception as copy_err:
            print(f"Failed to copy '{file_name}' to review bucket: {copy_err}")

    # 4. Insert row into BigQuery
    table_id = f"{PROJECT_ID}.{BQ_DATASET}.{BQ_TABLE}"
    print(f"Inserting record into BigQuery: {table_id}...")
    try:
        table_ref = bigquery_client.get_table(table_id)
        job_config = bigquery.LoadJobConfig(
            write_disposition="WRITE_APPEND",
            schema=table_ref.schema
        )
        load_job = bigquery_client.load_table_from_json([row_to_insert], table_id, job_config=job_config)
        load_job.result()  # Blocks until the load job completes
        print(f"Successfully inserted extracted data for '{file_name}' into BigQuery.")
    except Exception as e:
        print(f"Encountered errors while loading data into BigQuery for '{file_name}': {e}")