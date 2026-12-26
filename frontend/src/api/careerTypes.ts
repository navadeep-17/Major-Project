export interface OccupationSource {
  publisher: string;
  release: "31.0";
  release_date: string;
  source_url: string;
  archive_sha256: string;
  retrieved_at: string;
  jurisdiction: "US";
  india_pathway_applicability: "unassessed";
  license_url: string;
}

interface ElementObservation {
  element_id: string;
  name: string;
  description: string | null;
  source_file: string;
  source_row: number;
}

export interface RatingObservation extends ElementObservation {
  scale_id: string;
  scale_name: string;
  value: number;
  date: string;
  domain_source: string;
  n: number | null;
  standard_error: number | null;
  lower_ci_bound: number | null;
  upper_ci_bound: number | null;
  recommend_suppress: boolean | null;
  not_relevant: boolean | null;
}

export interface SoftwareObservation extends ElementObservation {
  workplace_example: string;
  hot_technology: boolean | null;
  in_demand: boolean | null;
}

export interface CareerSummary {
  occupation_id: string;
  title: string;
  description: string | null;
  source: OccupationSource;
  source_file: string;
}

export interface CareerDetail extends CareerSummary {
  career_interest_types: RatingObservation[] | null;
  specific_interest_areas: RatingObservation[] | null;
  essential_skills: RatingObservation[] | null;
  transferable_skills: RatingObservation[] | null;
  work_activities: RatingObservation[] | null;
  software_skills: SoftwareObservation[] | null;
}

export interface CareerListResponse {
  items: CareerSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_previous: boolean;
  query: string;
  family: string | null;
  /** Every career family among the searched careers, before one is chosen. */
  families: { code: string; title: string; count: number }[];
  generation: string;
  source: OccupationSource;
  attribution: string;
}

export interface CareerDetailResponse {
  career: CareerDetail;
  generation: string;
  attribution: string;
}
