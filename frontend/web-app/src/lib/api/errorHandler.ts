import axios from 'axios';

export function parseApiError(error: unknown): {
  message: string;
  fieldErrors?: Record<string, string>;
} {
  if (!axios.isAxiosError(error)) {
    return { message: 'Something went wrong. Please try again.' };
  }

  const axiosError = error;

  if (!axiosError.response) {
    return { message: 'Could not connect to the server. Check your network connection.' };
  }

  const status = axiosError.response.status;
  const responseData = axiosError.response.data as {
    message?: string;
    detail?: Array<{ loc: string[]; msg: string }>;
  };

  if (status === 422) {
    const detail = responseData?.detail as Array<{ loc: string[]; msg: string }>;
    const fieldErrors: Record<string, string> = {};
    detail?.forEach((d) => {
      const field = d.loc[1];
      fieldErrors[field] = d.msg;
    });
    return { message: 'Validation failed.', fieldErrors };
  }

  if (status === 400 || status === 401 || status === 409) {
    return { message: responseData?.message ?? 'Request failed.' };
  }

  if (status === 403) {
    return { message: "You don't have permission to perform this action." };
  }

  if (status === 404) {
    return { message: 'The requested resource was not found.' };
  }

  if (status === 502) {
    return { message: 'External service unavailable. Please try again in a moment.' };
  }

  return { message: 'Something went wrong. Please try again.' };
}
