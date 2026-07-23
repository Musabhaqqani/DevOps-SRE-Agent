import {
  AlertTriangleIcon,
  CpuIcon,
  SendIcon,
  ClockIcon,
  UploadCloudIcon,
  CheckCircleIcon,
  PlayCircleIcon,
} from "../components/icons";

export const IncidentStageIcons = {
  received: AlertTriangleIcon,
  analyzing: CpuIcon,
  fix_proposed: SendIcon,
  validating: ClockIcon,
  pr_raised: UploadCloudIcon,
  reviewed: CheckCircleIcon,
  deploying: PlayCircleIcon,
  resolved: CheckCircleIcon,
};
