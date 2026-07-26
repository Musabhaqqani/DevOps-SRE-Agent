import {
  AlertTriangleIcon,
  CpuIcon,
  SendIcon,
  ClockIcon,
  UploadCloudIcon,
  CheckCircleIcon,
} from "../components/icons";

export const IncidentStageIcons = {
  received: AlertTriangleIcon,
  analyzing: CpuIcon,
  fix_proposed: SendIcon,
  validating: ClockIcon,
  pr_raised: UploadCloudIcon,
  reviewed: CheckCircleIcon,
  resolved: CheckCircleIcon,
};
